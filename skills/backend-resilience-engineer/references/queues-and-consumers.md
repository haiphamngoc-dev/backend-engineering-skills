# Queues & Consumers — Reference

Load when choosing a broker, designing message flows, or reviewing producer/consumer code.

## 1. Broker selection

| Need | Prefer | Why |
| --- | --- | --- |
| Distribute tasks to workers, per-message ack, delays, priorities | RabbitMQ, SQS, Cloud Tasks | Work-queue semantics |
| Event log, multiple independent consumers, replay, high throughput | Kafka, Pulsar, Kinesis, Redpanda | Retained ordered log + offsets |
| Strict per-entity ordering on managed cloud | SQS FIFO (message group), Kafka partition key | Ordered within group/partition |
| Low volume, already on PostgreSQL | DB table + `FOR UPDATE SKIP LOCKED` | No new infra; transactional with data |

## 2. Delivery semantics

- **At-most-once:** ack before processing ⇒ message loss on crash. Rarely acceptable.
- **At-least-once:** ack after processing ⇒ duplicates on crash/redelivery. **Default.**
- **Exactly-once:** only *effectively* achievable = at-least-once + idempotent processing.
  Kafka transactions give exactly-once for read-process-write *within Kafka*; external side
  effects still need idempotency.

## 3. Message envelope

```json
{
  "id": "01JE7Z9K3Q8V5X2M4N6P0R1S2T",
  "type": "order.paid",
  "version": 3,
  "occurred_at": "2026-12-01T16:20:00.123Z",
  "source": "payment-service",
  "subject": "order:8f3c2a",
  "sequence": 42,
  "traceparent": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
  "data": { "order_id": "8f3c2a", "amount": 125000, "currency": "VND" }
}
```

- `id` = dedupe key; `subject` = partition/ordering key; `sequence`/`version` = stale-event detection.
- Carry trace context in headers/attributes (W3C `traceparent`) for end-to-end tracing.
- Consider CloudEvents as a standard envelope.
- Prefer "thin" events + fetch, or "fat" events with full state — decide explicitly; fat events
  avoid read-after-event races but couple schemas.

## 4. Consumer processing loop

```text
loop:
  batch = poll(max = prefetch)
  for msg in batch:
     with deadline(processing_timeout):
        try:
           handle_idempotently(msg)          # dedupe + effect in one tx
           ack(msg)                          # or commit offset after batch
        except Transient as e:
           schedule_retry(msg, attempt+1, backoff_with_jitter)   # retry topic / nack with delay
        except Permanent as e:
           send_to_dlq(msg, error=e); ack(msg)
        except MaxAttemptsExceeded:
           send_to_dlq(msg, error=last_error); ack(msg)
on SIGTERM: stop polling, finish in-flight (bounded), commit/ack, close
```

Kafka specifics:

- Commit offsets after processing (disable auto-commit or ensure processing completes before poll).
- A failing message blocks its partition if retried in place — use retry topics
  (`orders.retry.1m`, `orders.retry.10m`, `orders.dlq`) to keep the partition flowing,
  accepting reordering for that message (use `sequence` to guard).
- Keep processing time per poll < `max.poll.interval.ms`; rebalances cause redelivery.

RabbitMQ / SQS specifics:

- RabbitMQ: manual ack, `basic.qos(prefetch)`, dead-letter exchange + TTL queues for delayed retry,
  quorum queues for durability.
- SQS: visibility timeout > max processing time (extend for long jobs), `maxReceiveCount` →
  DLQ redrive policy, FIFO `MessageGroupId` for ordering, `MessageDeduplicationId` (5-min window only).

## 5. Ordering guard

```sql
UPDATE orders SET status = $1, last_event_seq = $2
WHERE id = $3 AND last_event_seq < $2;
-- 0 rows => stale or duplicate event, safe to ignore
```

## 6. DLQ operations

- Alert when DLQ depth > 0 (or above a small threshold) and on DLQ age.
- Store error class, message, stack fingerprint, attempt count, original topic/queue in headers.
- Provide a redrive tool (re-publish selected messages after fix) with rate limiting.
- Track DLQ'd message rate as a quality metric per consumer.

## 7. Sizing and monitoring

| Metric | Meaning | Alert idea |
| --- | --- | --- |
| Consumer lag / queue depth | backlog | sustained growth over N minutes |
| Age of oldest message | user-visible delay | > SLO for async work (e.g. 5 min) |
| Processing duration histogram | worker capacity | p99 near visibility/poll timeout |
| Retry rate / DLQ rate | failure rate | spike vs baseline |
| Rebalances (Kafka) | instability | frequent rebalances |

Autoscale workers on lag/age (e.g. KEDA). Number of Kafka consumers in a group beyond the
number of partitions sits idle — plan partitions for peak parallelism.

## 8. Schema evolution

- Use Avro/Protobuf with a schema registry (or JSON Schema) and compatibility mode
  (BACKWARD/FULL).
- Add optional fields only; never repurpose or remove fields consumers still read; bump `version`
  for breaking changes and dual-publish during migration.

## 9. Review checklist

- [ ] Publish tied to DB change uses outbox
- [ ] Ack after processing; idempotent handler with dedupe in same transaction
- [ ] Partition key chosen for required ordering; stale-event guard where order matters
- [ ] Transient vs permanent errors classified; delayed retries; DLQ with alerting and redrive
- [ ] Prefetch/batch sized; processing timeout < visibility timeout / poll interval
- [ ] Graceful shutdown; trace context propagated
- [ ] Lag / oldest-age metrics and autoscaling
