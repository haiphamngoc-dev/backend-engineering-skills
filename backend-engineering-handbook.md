# Cẩm Nang Nền Tảng Backend Engineering: 15 Khái Niệm Cốt Lõi & Góc Nhìn Thực Chiến

Tài liệu này hệ thống hóa 15 khái niệm nền tảng quyết định **tính đúng đắn, hiệu năng và độ tin cậy** của một hệ thống Backend — đi từ tầng bảo mật, lưu trữ dữ liệu đến xử lý phân tán và khả năng quan sát hệ thống.

Mỗi khái niệm được trình bày theo cấu trúc:

- **Bản chất** — khái niệm giải quyết vấn đề gì.
- **Cơ chế hoạt động** — nó vận hành ra sao ở mức kỹ thuật.
- **Góc nhìn thực chiến** — những bẫy, đánh đổi và kinh nghiệm khi chạy production.
- **Sai lầm thường gặp** — tóm tắt nhanh để tự rà soát.

> **Lưu ý về tính tuyệt đối:** Hầu hết các khuyến nghị trong tài liệu là *mặc định an toàn*, không phải chân lý bất biến. Khi một quy tắc có ngoại lệ đáng kể, tài liệu sẽ nêu rõ. Ví dụ cụ thể theo PostgreSQL / MySQL được ghi chú khi hành vi giữa các hệ quản trị khác nhau.

---

## Mục lục

- **Phần 1 – Bảo mật & Kiểm soát truy cập**
  - [01. Authentication](#01-authentication-xác-thực-danh-tính)
  - [02. Authorization](#02-authorization-kiểm-tra-quyền-truy-cập)
- **Phần 2 – Hiệu năng & Cơ sở dữ liệu**
  - [03. Caching](#03-caching-lưu-kết-quả-để-dùng-lại)
  - [04. Database Indexing](#04-database-indexing-chỉ-mục-cơ-sở-dữ-liệu)
  - [05. Transactions](#05-transactions-giao-dịch-cơ-sở-dữ-liệu)
  - [06. Connection Pooling](#06-connection-pooling-tái-sử-dụng-kết-nối-db)
  - [07. Pagination](#07-pagination-phân-trang-dữ-liệu)
- **Phần 3 – Kiểm soát lưu lượng & Xử lý bất đồng bộ**
  - [08. Rate Limiting](#08-rate-limiting-giới-hạn-tốc-độ-yêu-cầu)
  - [09. Queues](#09-queues-hàng-đợi--xử-lý-bất-đồng-bộ)
  - [10. Timeouts](#10-timeouts-giới-hạn-thời-gian-chờ)
  - [11. Retries](#11-retries-thử-lại-có-kiểm-soát)
  - [12. Idempotency](#12-idempotency-tính-lũy-đẳng)
- **Phần 4 – Hạ tầng, Độ tin cậy & Khả năng quan sát**
  - [13. Load Balancing](#13-load-balancing-phân-phối-lưu-lượng)
  - [14. Logging](#14-logging-ghi-nhận-sự-kiện)
  - [15. Observability](#15-observability-khả-năng-quan-sát-hệ-thống)
- [Phụ lục: Checklist tự rà soát trước khi lên Production](#phụ-lục-checklist-tự-rà-soát-trước-khi-lên-production)

> Thứ tự Timeouts → Retries → Idempotency được sắp liền nhau có chủ đích: ba khái niệm này là một bộ ba không thể tách rời. Timeout tạo ra trạng thái bất định, Retry xử lý trạng thái đó, và Idempotency là điều kiện để Retry an toàn.

---

## Phần 1: Bảo mật & Kiểm soát truy cập

### 01. Authentication (Xác thực danh tính)

**Bản chất:** Xác minh danh tính của chủ thể gửi yêu cầu (người dùng, thiết bị hoặc dịch vụ khác) — trả lời câu hỏi *"Bạn là ai?"*.

**Cơ chế hoạt động:**

1. Tại bước đăng nhập, hệ thống đối chiếu bằng chứng xác thực: mật khẩu, Passkey/WebAuthn, đăng nhập liên kết qua OAuth 2.0/OIDC, hoặc chứng chỉ mTLS / workload identity (SPIFFE, cloud IAM) đối với giao tiếp service-to-service.
2. Hệ thống cấp phát một **bằng chứng phiên** (Session ID hoặc Token).
3. Ở các request tiếp theo, backend trích xuất định danh **từ bằng chứng này** — không bao giờ tin `userId` do client tự truyền trong payload.

**Góc nhìn thực chiến:**

- **Stateless (JWT / PASETO) vs. Stateful (Opaque Token + Redis/DB):**
  - Token tự chứa (JWT) giúp không phải tra cứu kho lưu trữ ở mỗi request, nhưng **không thể thu hồi trước hạn** nếu không bổ sung cơ chế khác.
  - Opaque token thu hồi được tức thì nhưng tốn một lần tra cứu mỗi request.
  - **Mô hình lai phổ biến:** Access Token ngắn hạn (5–15 phút) + **Refresh Token Rotation** lưu phía server. Khi thu hồi, refresh token bị vô hiệu ngay, nhưng access token đã phát **vẫn hợp lệ đến khi hết hạn**. Nếu cần thu hồi tức thì (tài khoản bị xâm nhập, đổi mật khẩu), bổ sung **denylist** theo `jti` hoặc `session_version` của user, kiểm tra trên Redis.
  - **Phát hiện tái sử dụng refresh token:** nếu một refresh token đã được xoay vòng mà lại được dùng lần nữa → dấu hiệu bị đánh cắp → thu hồi toàn bộ "token family" của phiên đó.
- **Xác thực JWT đúng cách:** Cố định danh sách thuật toán được chấp nhận (chặn `alg: none` và tấn công nhầm lẫn HS256/RS256), luôn kiểm tra `exp`, `iss`, `aud`; xoay vòng khóa ký qua JWKS có `kid`.
- **Lưu trữ token phía trình duyệt:**
  - Tránh lưu token nhạy cảm trong `localStorage`/`sessionStorage` — bất kỳ lỗ hổng XSS nào cũng đọc được.
  - Ưu tiên cookie với cờ `HttpOnly`, `Secure`, `SameSite=Lax` (hoặc `Strict`), kèm tiền tố `__Host-` khi có thể.
  - **Dùng cookie thì phải chống CSRF:** `SameSite` giảm đáng kể rủi ro nhưng không phải lá chắn duy nhất — kết hợp CSRF token (synchronizer/double-submit) cho các request thay đổi trạng thái, và kiểm tra header `Origin`.
  - Với SPA, cân nhắc mô hình **BFF (Backend-for-Frontend)**: token OAuth nằm ở server BFF, trình duyệt chỉ giữ session cookie.
  - Lưu ý: `HttpOnly` chỉ ngăn *đọc trộm* token; XSS vẫn có thể *gửi request thay người dùng*. Chống XSS (CSP, escape output) vẫn là bắt buộc.
- **Bảo mật mật khẩu:**
  - Không dùng hàm băm nhanh (MD5, SHA-1, SHA-256) dù có salt. Dùng hàm băm chậm chuyên dụng: **Argon2id** (ưu tiên), **scrypt**, **bcrypt**, hoặc **PBKDF2** khi cần tuân thủ FIPS. Các thuật toán này tự quản lý salt riêng cho từng mật khẩu.
  - Lưu ý bcrypt chỉ xử lý 72 byte đầu tiên của mật khẩu.
  - Kiểm tra mật khẩu mới với danh sách mật khẩu đã bị lộ (ví dụ HIBP k-anonymity API); khuyến khích MFA/Passkey.
- **Chống tấn công dò mật khẩu:** Rate limit theo tài khoản *và* theo IP cho endpoint đăng nhập (xem mục 08); thông báo lỗi chung chung ("Sai thông tin đăng nhập") để không lộ việc tài khoản có tồn tại hay không.

**Sai lầm thường gặp:** Tin `userId` từ client · JWT không có cơ chế thu hồi · chuyển sang cookie nhưng quên CSRF · băm mật khẩu bằng SHA-256.

---

### 02. Authorization (Kiểm tra quyền truy cập)

**Bản chất:** Xác định chủ thể *đã xác thực* có được phép thực hiện một hành động cụ thể trên một tài nguyên cụ thể hay không — *"Bạn được làm gì?"*.

**Cơ chế hoạt động:** Mọi endpoint thao tác dữ liệu phải kiểm tra bộ ba **Chủ thể (Subject) + Hành động (Action) + Tài nguyên (Resource)** tại backend. Ví dụ: người dùng A được *đọc* đơn hàng X nhưng không được *sửa* đơn hàng Y. Ẩn nút trên UI chỉ phục vụ trải nghiệm, **không có giá trị bảo mật**.

**Góc nhìn thực chiến:**

- **Phòng chống IDOR / BOLA (Broken Object Level Authorization):** Đây là lỗ hổng xếp hạng số 1 trong OWASP API Security Top 10. Attacker chỉ cần đổi `order_id` trên URL/body để xem dữ liệu người khác.
  - Gắn điều kiện sở hữu ngay trong truy vấn: `WHERE id = ? AND owner_id = ?` (hoặc `tenant_id = ?`), hoặc kiểm tra quyền ngay sau khi lấy bản ghi.
  - Trả về `404 Not Found` thay vì `403 Forbidden` khi không muốn lộ sự tồn tại của tài nguyên.
  - Dùng ID khó đoán (UUID) chỉ là lớp *giảm thiểu*, **không thay thế** cho việc kiểm tra quyền.
- **Cô lập đa khách hàng (Multi-tenancy):** Với SaaS, `tenant_id` phải đến từ bằng chứng xác thực, không phải từ request. Cân nhắc **Row-Level Security** của PostgreSQL làm lớp phòng thủ chiều sâu.
- **Kiểm tra quyền ở cấp trường dữ liệu:** Chặn *Mass Assignment* — không bind thẳng request body vào entity (user tự gửi `"role": "admin"`). Dùng DTO/allowlist cho các trường được phép ghi; ẩn các trường nhạy cảm khi trả về.
- **Tiến hóa mô hình phân quyền:**
  - **RBAC (Role-Based):** Gán quyền theo vai trò (`Admin`, `Editor`, `Viewer`). Đơn giản, dễ audit, nhưng dễ "bùng nổ role" khi nghiệp vụ phức tạp.
  - **ABAC (Attribute-Based):** Đánh giá dựa trên thuộc tính của chủ thể, tài nguyên và ngữ cảnh (phòng ban, trạng thái tài nguyên, thời gian, IP).
  - **ReBAC (Relationship-Based — mô hình Google Zanzibar, OpenFGA, SpiceDB):** Phân quyền dạng đồ thị quan hệ, phù hợp cho cấu trúc phân cấp (thư mục lồng nhau, tổ chức đa cấp kiểu Google Drive).
  - Thực tế các hệ thống thường **kết hợp**: RBAC cho quyền thô, ABAC/ReBAC cho quyền mức tài nguyên.
- **Tập trung hóa logic phân quyền:** Đưa quyết định phân quyền về một lớp/policy engine duy nhất (OPA/Rego, Cedar, OpenFGA hoặc một module nội bộ) thay vì rải `if` khắp code — dễ test, dễ audit.
- **Deny-by-Default & Least Privilege:** Mặc định từ chối mọi yêu cầu trừ khi có quy tắc cho phép rõ ràng; cấp quyền tối thiểu cần thiết, kể cả cho service account.

**Sai lầm thường gặp:** Chỉ kiểm tra "đã đăng nhập" mà không kiểm tra quyền sở hữu · tin `tenant_id` từ client · bind request body thẳng vào entity.

---

## Phần 2: Hiệu năng & Cơ sở dữ liệu

### 03. Caching (Lưu kết quả để dùng lại)

**Bản chất:** Lưu tạm kết quả của các tác vụ tốn kém (truy vấn phức tạp, gọi API ngoài, tính toán nặng) vào tầng lưu trữ tốc độ cao (RAM cục bộ, Redis/Memcached, CDN) để phục vụ các lần đọc lặp lại.

**Cơ chế hoạt động — Cache-Aside (Lazy Loading):**

1. Đọc cache → nếu có (**Cache Hit**) thì trả về ngay.
2. Nếu không có (**Cache Miss**) → đọc DB → ghi vào cache kèm **TTL** → trả về.
3. Khi dữ liệu gốc thay đổi → ghi DB trước, sau đó **xóa** key cache.

Các mô hình khác: *Read-Through*, *Write-Through*, *Write-Behind* (rủi ro mất dữ liệu nếu cache sập trước khi kịp ghi xuống DB).

**Góc nhìn thực chiến:**

- **Cache Invalidation — vì sao xóa thay vì cập nhật:** Cập nhật đè dễ gặp race condition giữa hai luồng ghi, khiến giá trị cũ ghi đè giá trị mới. Tuy nhiên, **xóa vẫn còn một khe race**: luồng đọc A miss cache, đọc DB (giá trị cũ) → luồng ghi B cập nhật DB và xóa cache → A ghi giá trị cũ vào cache. Các cách giảm thiểu:
  - **TTL luôn bắt buộc** — giới hạn thời gian tồn tại tối đa của dữ liệu sai.
  - **Delayed double-delete:** xóa lần hai sau một khoảng trễ ngắn.
  - **Lease / version check:** chỉ cho phép ghi cache nếu phiên bản dữ liệu mới hơn (mô hình *lease* của Facebook Memcache).
- **CDC-based invalidation:** Đọc binlog/WAL (Debezium → Kafka) để xóa cache bất đồng bộ giúp **không bỏ sót** điểm ghi nào (kể cả ghi từ service khác, script migration). Lưu ý đây vẫn là *eventual consistency* với độ trễ vài trăm mili-giây, không phải nhất quán mạnh.
- **Ba thảm họa cache dưới tải cao:**
  1. **Cache Penetration (Xuyên thủng):** Liên tục truy vấn các key không tồn tại khiến mọi request đi thẳng xuống DB. Xử lý: cache cả kết quả rỗng (*negative caching*, TTL ngắn ~30–60s), hoặc **Bloom Filter** chặn từ trước; kết hợp validate input và rate limit.
  2. **Cache Breakdown / Stampede (Vỡ điểm nóng):** Một hot key vừa hết hạn, hàng nghìn request đồng loạt xuống DB để tái tạo. Xử lý:
     - **Singleflight / request coalescing:** gom các request cùng key thành một truy vấn DB — lưu ý chỉ hiệu quả *trong một process*; với nhiều instance cần thêm distributed lock.
     - **Stale-while-revalidate:** trả dữ liệu cũ trong khi một luồng nền làm mới.
     - **Probabilistic early expiration (XFetch):** làm mới ngẫu nhiên trước khi hết hạn.
  3. **Cache Avalanche (Tuyết lở):** Hàng loạt key hết hạn cùng lúc, hoặc cả cụm cache sập. Xử lý: **TTL Jitter** (ví dụ `300s + random(0, 60s)`); cache cluster có replica; circuit breaker/giới hạn đồng thời để bảo vệ DB khi cache mất.
- **Phân tách dữ liệu riêng tư:** Key chứa dữ liệu cá nhân phải nhúng `user_id`/`tenant_id` (hoặc hash quyền) vào tên key. Với HTTP cache/CDN, dùng `Cache-Control: private` hoặc `no-store` cho phản hồi cá nhân hóa và cấu hình `Vary` đúng — CDN cache nhầm phản hồi có cookie là sự cố rò rỉ dữ liệu kinh điển.
- **Quản lý bộ nhớ:** Đặt `maxmemory` và chính sách eviction phù hợp (`allkeys-lru`/`allkeys-lfu`); tránh *big key* (giá trị hàng MB) và *hot key* tập trung vào một shard.
- **Đo lường:** Theo dõi hit ratio, độ trễ, eviction rate. Cache hit ratio thấp nghĩa là cache đang tốn tiền mà không có tác dụng.

**Sai lầm thường gặp:** Cache không có TTL · update cache thay vì delete · cache dữ liệu cá nhân bằng key dùng chung · coi cache là nguồn dữ liệu chính.

---

### 04. Database Indexing (Chỉ mục cơ sở dữ liệu)

**Bản chất:** Cấu trúc dữ liệu phụ trợ giúp DB định vị bản ghi nhanh mà không phải quét toàn bộ bảng (Full Table Scan / Seq Scan). Các loại phổ biến: **B-Tree** (mặc định, hỗ trợ so sánh bằng, khoảng và sắp xếp), **Hash** (chỉ so sánh bằng), **GIN** (full-text, JSONB, mảng), **GiST/SP-GiST** (dữ liệu không gian, khoảng), **BRIN** (bảng rất lớn có dữ liệu tương quan với thứ tự vật lý, như log theo thời gian).

**Cơ chế hoạt động:** B-Tree giữ các khóa đã sắp xếp trong một cây cân bằng; tìm kiếm một khóa tốn $O(\log N)$ bước, sau đó quét tuần tự các lá kề nhau cho truy vấn khoảng. Mỗi lá trỏ tới vị trí bản ghi (TID trong PostgreSQL) hoặc chứa khóa chính (secondary index trong InnoDB, nơi bảng chính chính là *clustered index*).

**Đánh đổi:** Tốn dung lượng và làm chậm thao tác ghi — mỗi `INSERT/UPDATE/DELETE` phải cập nhật mọi index liên quan — để đổi lấy tốc độ đọc.

**Góc nhìn thực chiến:**

- **Composite Index & quy tắc Leftmost Prefix:** Với index `(a, b, c)`:
  - Seek hiệu quả với điều kiện trên `(a)`, `(a, b)`, `(a, b, c)`.
  - Nếu chỉ lọc `(b, c)`, DB thường không thể seek bằng index này. Một số engine có **skip scan** (MySQL 8.0.13+, Oracle, PostgreSQL 18+) giúp tận dụng một phần khi cột `a` có ít giá trị phân biệt, nhưng đừng thiết kế dựa vào nó.
  - **Điều kiện khoảng "cắt" index:** với `WHERE a = ? AND b > ? AND c = ?`, chỉ `a` và `b` được dùng để seek; `c` chỉ còn được lọc sau. Quy tắc thiết kế: **cột so sánh bằng đặt trước, cột khoảng/sắp xếp đặt sau** (thường gọi là quy tắc *Equality → Sort → Range*).
  - Index có thể phục vụ cả `ORDER BY` (tránh bước sort) nếu thứ tự cột và chiều sắp xếp khớp.
- **Covering Index (Index-Only Scan):** Nếu mọi cột truy vấn cần (trong `SELECT`, `WHERE`, `ORDER BY`) đều có trong index, DB không phải truy cập bảng chính.
  - PostgreSQL: dùng `INCLUDE (...)` để thêm cột không cần sắp xếp; index-only scan chỉ thực sự bỏ qua heap khi *visibility map* được cập nhật (phụ thuộc VACUUM).
  - InnoDB: mọi secondary index đã ngầm chứa khóa chính.
- **Độ chọn lọc (Selectivity):** Điều quyết định là *giá trị đang lọc* chiếm bao nhiêu phần trăm bảng, không chỉ số giá trị phân biệt của cột.
  - Lọc `status = 'ACTIVE'` khi 95% bản ghi là ACTIVE → planner sẽ chọn Seq Scan, index vô dụng.
  - Lọc `status = 'PENDING'` khi chỉ 0.5% là PENDING → index rất hiệu quả, dù cột chỉ có 3 giá trị.
  - Giải pháp tối ưu cho phân phối lệch: **Partial Index** — `CREATE INDEX ... ON orders (created_at) WHERE status = 'PENDING'` (PostgreSQL, SQLite). MySQL không hỗ trợ partial index; có thể thay bằng tách bảng hoặc functional index tùy trường hợp.
- **Những thứ làm index "biến mất":** Bọc cột trong hàm (`WHERE LOWER(email) = ?`, `WHERE DATE(created_at) = ?`) → dùng *expression index* hoặc viết lại điều kiện thành khoảng; ép kiểu ngầm (so sánh cột `VARCHAR` với số); `LIKE '%abc'` (wildcard ở đầu) → dùng trigram/full-text index.
- **Kiểm soát số lượng index:** Index thừa làm chậm ghi, tốn RAM buffer pool. Định kỳ rà soát index không được dùng (`pg_stat_user_indexes`, `sys.schema_unused_indexes`) và index trùng lặp.
- **Tạo index trên production:** Dùng `CREATE INDEX CONCURRENTLY` (PostgreSQL) hoặc online DDL (`ALGORITHM=INPLACE, LOCK=NONE` của MySQL, gh-ost, pt-online-schema-change) để không khóa bảng.
- **Kiểm chứng bằng query plan:** Luôn chạy `EXPLAIN (ANALYZE, BUFFERS)` (PostgreSQL) hoặc `EXPLAIN ANALYZE` (MySQL 8) trên dữ liệu có phân phối sát production; giữ thống kê mới (`ANALYZE`). Bật slow query log / `pg_stat_statements` để tìm truy vấn cần tối ưu dựa trên dữ liệu thực.

**Sai lầm thường gặp:** Đánh index mọi cột · đặt cột khoảng trước cột so sánh bằng · dùng hàm trên cột được index · tạo index chặn ghi trên bảng lớn.

---

### 05. Transactions (Giao dịch cơ sở dữ liệu)

**Bản chất:** Gom nhiều thao tác đọc/ghi thành một đơn vị công việc nguyên tử: hoặc tất cả được áp dụng (`COMMIT`), hoặc không thao tác nào được áp dụng (`ROLLBACK`).

**Cơ chế hoạt động:** Bảo đảm các tính chất **ACID**:

- **Atomicity** — thực hiện qua undo log / phiên bản dữ liệu; rollback hủy mọi thay đổi chưa commit.
- **Consistency** — dữ liệu luôn thỏa mãn các ràng buộc (khóa ngoại, `UNIQUE`, `CHECK`). Phần lớn tính nhất quán *nghiệp vụ* vẫn do ứng dụng chịu trách nhiệm.
- **Isolation** — các giao dịch đồng thời không nhìn thấy trạng thái dở dang của nhau, ở mức độ do *isolation level* quyết định. Hầu hết DB hiện đại dùng **MVCC**: mỗi giao dịch đọc từ một snapshot, người đọc không chặn người ghi.
- **Durability** — đã commit thì không mất, nhờ ghi **WAL / redo log** xuống đĩa trước khi xác nhận commit.

**Góc nhìn thực chiến:**

- **Hiểu đúng các hiện tượng bất thường (anomalies):** Dirty Read, Non-Repeatable Read, Phantom Read, và hai hiện tượng gây lỗi nhiều nhất trong thực tế:
  - **Lost Update:** hai giao dịch cùng đọc số dư 100, cùng trừ 10 rồi ghi 90 → mất một lần trừ.
  - **Write Skew:** hai bác sĩ cùng kiểm tra "còn ≥ 2 người trực" rồi cùng xin nghỉ → không còn ai trực. Mỗi giao dịch đều hợp lệ khi đứng riêng.
- **Isolation Levels — mặc định khác nhau giữa các DB:**
  - **PostgreSQL** mặc định `Read Committed`: không có Dirty Read nhưng vẫn gặp Non-Repeatable Read và Lost Update. `Repeatable Read` của PostgreSQL thực chất là **Snapshot Isolation** — chặn cả Phantom và phát hiện Lost Update (báo lỗi serialization), nhưng vẫn bị Write Skew.
  - **MySQL InnoDB** mặc định `Repeatable Read`: đọc thường (consistent read) dùng snapshot, còn đọc khóa (`FOR UPDATE`) dùng gap/next-key lock để chặn phantom. Lưu ý `UPDATE ... SET x = x - 1` an toàn, nhưng mẫu "đọc rồi tính ở app rồi ghi" vẫn gặp Lost Update.
  - **`Serializable`:** an toàn nhất nhưng có giá. PostgreSQL dùng **SSI** — không chặn chờ nhưng sẽ hủy giao dịch xung đột với lỗi `40001`, **ứng dụng bắt buộc phải có logic retry**. MySQL ở mức này biến mọi lệnh đọc thành đọc có khóa chia sẻ, dễ tranh chấp khóa.
- **Các công cụ chống ghi đè đồng thời (chọn theo ngữ cảnh):**
  - **Cập nhật nguyên tử ngay trong câu lệnh:** `UPDATE inventory SET qty = qty - 1 WHERE id = ? AND qty >= 1` — đơn giản và hiệu quả nhất cho trừ tồn kho/số dư; kiểm tra số dòng bị ảnh hưởng.
  - **Khóa bi quan:** `SELECT ... FOR UPDATE` — khi phải đọc, tính toán phức tạp rồi mới ghi; giữ giao dịch thật ngắn. `FOR UPDATE SKIP LOCKED` hữu ích cho mô hình hàng đợi bằng bảng DB.
  - **Khóa lạc quan:** cột `version` — `UPDATE ... SET ..., version = version + 1 WHERE id = ? AND version = ?`; nếu 0 dòng bị ảnh hưởng thì đọc lại và thử lại. Phù hợp khi xung đột hiếm.
  - **Ràng buộc DB:** `UNIQUE`, `CHECK (balance >= 0)`, exclusion constraint — lá chắn cuối cùng không phụ thuộc vào code.
- **Deadlock:** Không thể loại bỏ hoàn toàn. Giảm thiểu bằng cách luôn khóa tài nguyên theo **cùng một thứ tự** (ví dụ theo ID tăng dần) và giữ giao dịch ngắn; xử lý lỗi deadlock bằng retry toàn bộ giao dịch.
- **Giữ Transaction ngắn nhất có thể:** Không đặt lời gọi HTTP/RPC, gửi email, hay chờ người dùng bên trong giao dịch DB. Việc này giữ connection và khóa dòng quá lâu, gây cạn connection pool, tăng deadlock, và (trên PostgreSQL) cản VACUUM dọn dẹp. Đặt `idle_in_transaction_session_timeout` và `statement_timeout` làm lưới an toàn.
- **Transactional Outbox Pattern — giải bài toán "dual write":** Không thể ghi DB và publish lên message broker một cách nguyên tử (ghi DB thành công nhưng publish thất bại, hoặc ngược lại). Giải pháp:
  1. Ghi sự kiện vào bảng `outbox` **trong cùng giao dịch** với thay đổi nghiệp vụ.
  2. Một tiến trình riêng (polling worker hoặc CDC như Debezium) đọc `outbox` và publish ra broker *sau khi* giao dịch đã commit.
  3. Outbox cho bảo đảm **at-least-once** → phía consumer bắt buộc phải idempotent (xem mục 12).
  - Với các tác dụng phụ không thể hoàn tác (email, gọi cổng thanh toán), cũng đẩy qua outbox thay vì gọi trực tiếp trong giao dịch. Với quy trình kéo dài nhiều service, dùng **Saga** với các bước bù trừ (compensating actions) thay vì giao dịch phân tán 2PC.

**Sai lầm thường gặp:** Đọc–tính–ghi mà không khóa (Lost Update) · gọi API ngoài trong giao dịch · dùng Serializable mà không có retry · publish event trực tiếp sau commit.

---

### 06. Connection Pooling (Tái sử dụng kết nối DB)

**Bản chất:** Duy trì một tập kết nối đã được thiết lập sẵn (TCP + TLS + xác thực DB) để các request mượn và trả lại, thay vì mở/đóng kết nối mới cho mỗi truy vấn. Với PostgreSQL, mỗi kết nối là một process riêng ở server, nên mở kết nối rất tốn kém.

**Cơ chế hoạt động:** Mượn kết nối từ pool → thực thi → **luôn trả kết nối về pool** bất kể thành công hay lỗi (`try-with-resources`, `finally`, `defer`, context manager). Pool tự kiểm tra kết nối hỏng và thay thế kết nối quá tuổi.

**Góc nhìn thực chiến:**

- **Bẫy pool size quá lớn:** Tăng `max_pool_size` lên 200 không làm DB nhanh hơn. Khi số truy vấn chạy song song vượt xa khả năng thực thi của DB, CPU tốn thời gian cho context switching, tranh chấp khóa và I/O → thông lượng *giảm*, độ trễ *tăng*. Pool nhỏ với hàng đợi ngắn thường cho kết quả tốt hơn.
- **Công thức khởi điểm** (từ PostgreSQL wiki, được tài liệu HikariCP trích dẫn):

  $$\text{connections} = (\text{số lõi CPU của DB server} \times 2) + \text{số ổ đĩa hiệu dụng}$$

  - "Lõi CPU" ở đây là của **DB server**, và con số này là *tổng số kết nối hoạt động* phía DB, không phải pool size của từng app instance.
  - Với SSD/NVMe, khái niệm "spindle" không còn chính xác — coi công thức là điểm bắt đầu rồi **load test** để tinh chỉnh.
  - Ước lượng nhu cầu phía app bằng **Little's Law**: `số kết nối cần ≈ RPS truy vấn × thời gian truy vấn trung bình (giây)`. Ví dụ 500 truy vấn/s × 10ms = 5 kết nối đang bận trung bình.
- **Tổng kết nối toàn cụm:** `Số pod × max_pool_size` (cộng với kết nối của job, migration, công cụ admin) phải nhỏ hơn `max_connections` của DB và chừa dư địa. Đặc biệt cẩn thận khi autoscaling — số pod tăng gấp đôi thì số kết nối cũng tăng gấp đôi.
- **Connection proxy khi scale ngang:**
  - PostgreSQL: **PgBouncer** (hoặc PgCat, Odyssey, RDS Proxy). Chế độ *transaction pooling* cho phép hàng nghìn client dùng chung vài chục kết nối thật, nhưng **làm hỏng các tính năng gắn với session**: `SET` cấp session, advisory lock cấp session, `LISTEN/NOTIFY`, bảng tạm; prepared statement chỉ được hỗ trợ từ PgBouncer 1.21+ khi bật `max_prepared_statements`.
  - MySQL: **ProxySQL** với cơ chế *connection multiplexing* (tự tắt multiplexing khi phát hiện trạng thái session).
- **Timeouts của pool:**
  - `connectionTimeout` (thời gian chờ mượn kết nối) ngắn, ví dụ 1–3 giây → fail-fast khi quá tải thay vì treo toàn bộ thread của web server.
  - `maxLifetime` ngắn hơn timeout kết nối của DB/load balancer/firewall vài chục giây để tránh dùng kết nối đã bị phía kia cắt ngầm.
  - Bật cảnh báo *leak detection* để phát hiện code mượn mà không trả.
- **Theo dõi:** số kết nối active/idle/pending và thời gian chờ mượn — đây là một chỉ số **Saturation** quan trọng (xem mục 15).

**Sai lầm thường gặp:** Pool size quá lớn · không tính tổng kết nối khi autoscale · dùng tính năng session-level sau PgBouncer transaction mode · quên trả kết nối khi có exception.

---

### 07. Pagination (Phân trang dữ liệu)

**Bản chất:** Chia tập kết quả lớn thành các trang có kích thước giới hạn để bảo vệ bộ nhớ, băng thông của server và tốc độ hiển thị phía client. Server phải **áp đặt giới hạn tối đa** cho `page_size` (ví dụ ≤ 100), không tin giá trị client gửi lên.

**Cơ chế hoạt động — hai phương pháp chính:**

- **Offset-based:** `ORDER BY id LIMIT 20 OFFSET 10000` — bỏ qua N bản ghi đầu.
- **Keyset / Cursor-based:** `WHERE id > :last_id ORDER BY id LIMIT 20` — lấy tiếp từ vị trí cuối cùng của trang trước.

**Góc nhìn thực chiến:**

- **Vì sao Offset chậm ở dữ liệu lớn:** Với `OFFSET 1000000`, DB vẫn phải đọc qua 1,000,020 dòng (theo thứ tự index, hoặc phải sắp xếp toàn bộ nếu không có index phù hợp) rồi bỏ đi 1,000,000 dòng đầu → chi phí tăng tuyến tính $O(N)$ theo độ sâu trang.
- **Offset còn sai về ngữ nghĩa khi dữ liệu thay đổi:** bản ghi mới chèn vào đầu danh sách → người dùng sang trang sau thấy **lặp** bản ghi; bản ghi bị xóa → **bỏ sót** bản ghi.
- **Thiết kế Keyset Pagination chuẩn:**
  - Chi phí mỗi trang ổn định ở mức $O(\log N + \text{page\_size})$ nhờ seek thẳng vào B-Tree — **với điều kiện có index khớp với thứ tự sắp xếp**, ví dụ `(created_at DESC, id DESC)`.
  - Khi sắp xếp theo cột có thể trùng (như `created_at`), bắt buộc thêm cột duy nhất làm **tie-breaker**:

    ```sql
    -- PostgreSQL: row value comparison tận dụng tốt composite index
    SELECT * FROM posts
    WHERE (created_at, id) < (:last_created_at, :last_id)
    ORDER BY created_at DESC, id DESC
    LIMIT 20;

    -- Dạng tương đương, an toàn cho mọi DB (MySQL tối ưu dạng này tốt hơn)
    WHERE created_at < :last_created_at
       OR (created_at = :last_created_at AND id < :last_id)
    ```

  - Lấy `LIMIT page_size + 1` để biết còn trang tiếp theo hay không, thay vì chạy `COUNT(*)`.
- **Cursor opaque:** Mã hóa vị trí con trỏ thành chuỗi opaque (ví dụ Base64 của JSON) để client không phụ thuộc vào cấu trúc nội bộ. Lưu ý **Base64 không phải mã hóa bảo mật** — nếu cần chống client sửa cursor, ký bằng HMAC hoặc mã hóa thật. Gắn kèm thông tin bộ lọc/sắp xếp vào cursor để không bị dùng lẫn giữa các truy vấn khác nhau.
- **Đánh đổi của Keyset:** Không nhảy được thẳng đến "trang 57", khó hiển thị tổng số trang. Phù hợp cho infinite scroll, API, đồng bộ dữ liệu. Nếu UI bắt buộc có số trang, giới hạn độ sâu tối đa của offset và dùng số đếm ước lượng (ví dụ từ thống kê của planner) thay cho `COUNT(*)` chính xác trên bảng lớn.

**Sai lầm thường gặp:** Không giới hạn `page_size` · offset sâu trên bảng lớn · keyset không có tie-breaker · không có index khớp với `ORDER BY`.

---

## Phần 3: Kiểm soát lưu lượng & Xử lý bất đồng bộ

### 08. Rate Limiting (Giới hạn tốc độ yêu cầu)

**Bản chất:** Kiểm soát số lượng yêu cầu một chủ thể được phép gửi trong một khoảng thời gian, dựa trên định danh (IP, User ID, API Key, Tenant, Endpoint). Mục tiêu: chống lạm dụng và brute-force, bảo vệ tài nguyên dùng chung, và bảo đảm công bằng giữa các khách hàng.

**Cơ chế hoạt động:** Bộ đếm kiểm tra "ngân sách" còn lại của chủ thể. Còn ngân sách thì cho đi tiếp; vượt ngưỡng thì từ chối ngay với `HTTP 429 Too Many Requests`, kèm header `Retry-After` và thường kèm thông tin hạn mức (`RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset` — theo bản thảo chuẩn IETF, hoặc các header `X-RateLimit-*` phổ biến).

**Góc nhìn thực chiến:**

- **Lựa chọn thuật toán:**
  - **Fixed Window:** Dễ cài đặt nhưng có lỗi biên cửa sổ — user có thể gửi 60 request ở giây 59 của phút thứ nhất và 60 request ở giây 01 của phút thứ hai → gấp đôi giới hạn trong 2 giây.
  - **Sliding Window Log:** Lưu timestamp từng request — chính xác tuyệt đối nhưng tốn bộ nhớ.
  - **Sliding Window Counter:** Ước lượng bằng trọng số giữa cửa sổ hiện tại và cửa sổ trước — gần chính xác, tốn ít bộ nhớ.
  - **Token Bucket:** Phổ biến nhất (AWS API Gateway, Stripe đều mô tả dùng token bucket) vì cho phép hấp thụ các đợt tăng tải ngắn (burst) trong khi vẫn giữ tốc độ trung bình.
  - **Leaky Bucket / GCRA:** Làm mượt lưu lượng đầu ra với tốc độ đều; GCRA (ví dụ module `redis-cell`) cho kết quả tương đương token bucket với chỉ một giá trị lưu trữ.
- **Triển khai phân tán:** Khi có nhiều instance, không giữ bộ đếm trong RAM cục bộ (mỗi instance sẽ cho phép N lần). Dùng **Redis + Lua script** (hoặc lệnh nguyên tử) để thao tác đọc–kiểm tra–tăng diễn ra nguyên tử.
  - Quyết định trước hành vi khi Redis sự cố: **fail-open** (cho qua — ưu tiên tính sẵn sàng) hay **fail-closed** (chặn — ưu tiên bảo vệ, ví dụ endpoint đăng nhập). Có thể kết hợp giới hạn cục bộ thô làm phương án dự phòng.
- **Chọn định danh cẩn thận:**
  - Giới hạn theo IP dễ chặn nhầm cả văn phòng/nhà mạng dùng chung IP (NAT, CGNAT) và kém hiệu quả với botnet nhiều IP.
  - Chỉ đọc IP thật từ `X-Forwarded-For` do **proxy tin cậy** của mình thêm vào; client có thể tự giả header này.
  - Với endpoint nhạy cảm (đăng nhập, OTP, quên mật khẩu), giới hạn theo *cả* tài khoản đích lẫn IP.
- **Phân tầng bảo vệ:** Rate limit thô (theo IP, chống DDoS tầng ứng dụng) đặt ở Edge/API Gateway (Cloudflare, Kong, Envoy); rate limit tinh (theo gói cước, User ID, chi phí từng endpoint) đặt ở tầng ứng dụng. Chống DDoS tầng mạng (L3/L4) thuộc về nhà cung cấp hạ tầng/CDN.
- **Rate limit ≠ bảo vệ quá tải:** Rate limit bảo vệ *theo từng khách hàng*. Để bảo vệ chính service khỏi quá tải tổng thể, cần thêm **load shedding / concurrency limit** (giới hạn số request xử lý đồng thời, từ chối sớm với `503` khi hàng đợi nội bộ đầy).

**Sai lầm thường gặp:** Bộ đếm trong RAM cục bộ · tin `X-Forwarded-For` từ client · không có `Retry-After` · không định nghĩa hành vi khi Redis chết.

---

### 09. Queues (Hàng đợi & Xử lý bất đồng bộ)

**Bản chất:** Tách các tác vụ nặng hoặc không cần phản hồi tức thì (gửi email, xuất báo cáo, xử lý video, đồng bộ dữ liệu) ra khỏi luồng xử lý chính của HTTP request thông qua một trung gian lưu trữ bền vững (message broker). Đồng thời giúp **san phẳng tải đột biến** và tách rời các service (bên gửi không cần bên nhận đang sống).

**Cơ chế hoạt động:** Producer đẩy message vào hàng đợi rồi phản hồi người dùng ngay (thường là `202 Accepted` kèm ID để tra cứu trạng thái) → Consumer lấy message ra xử lý và chỉ gửi xác nhận (`ACK`/commit offset) **sau khi** đã hoàn tất công việc.

**Góc nhìn thực chiến:**

- **Message Queue (RabbitMQ, SQS) vs. Event Streaming Log (Kafka, Pulsar, Kinesis):**
  - *Queue:* message bị xóa sau khi được `ACK`; phù hợp chia việc cho nhiều worker (work distribution).
  - *Log:* giữ message theo thứ tự trong thời gian dài; nhiều consumer group độc lập tự quản lý vị trí đọc (offset) và có thể **phát lại (replay)**. Phù hợp cho event-driven architecture, CDC, pipeline dữ liệu.
- **At-Least-Once là thực tế:** Nếu worker xử lý xong nhưng chết hoặc rớt mạng trước khi kịp `ACK`, broker sẽ giao lại message. Trong hệ phân tán không thể bảo đảm "exactly-once delivery" đầu-cuối khi có tác dụng phụ ra hệ thống bên ngoài. Kafka có *exactly-once semantics* nhưng chỉ trong phạm vi đọc–xử lý–ghi **nội bộ Kafka** (transactions). → Mọi consumer phải được thiết kế **idempotent** (xem mục 12), ví dụ lưu `message_id` đã xử lý trong cùng giao dịch với thay đổi nghiệp vụ.
- **Thứ tự xử lý (Ordering):** Hầu hết hệ thống chỉ bảo đảm thứ tự trong phạm vi một partition (Kafka) hoặc một message group (SQS FIFO). Chọn **partition key** theo thực thể nghiệp vụ (ví dụ `order_id`) để mọi sự kiện của cùng một đơn hàng được xử lý tuần tự. Retry hoặc nhiều consumer song song có thể làm đảo thứ tự — nên mang số phiên bản trong message để consumer bỏ qua sự kiện cũ.
- **Retry, Dead Letter Queue (DLQ) & Poison Message:**
  - Retry có độ trễ tăng dần (delay queue / retry topic), không retry ngay lập tức liên tục.
  - Message lỗi sau số lần thử tối đa được đẩy sang **DLQ** để không chặn hàng đợi chính, kèm thông tin lỗi để điều tra; có công cụ để *redrive* (đưa lại) sau khi sửa lỗi; đặt cảnh báo khi DLQ có message.
  - Phân loại lỗi: lỗi vĩnh viễn (dữ liệu sai định dạng) nên vào DLQ ngay, không retry vô ích.
- **Backpressure & giới hạn tiêu thụ:** Giới hạn số message chưa `ACK` mà một worker nhận cùng lúc (`prefetch count` trong RabbitMQ, `max.poll.records` trong Kafka) để không tràn RAM. Đặt *visibility timeout* (SQS) / thời gian xử lý tối đa lớn hơn thời gian xử lý thực tế, nếu không message sẽ bị giao lại khi đang xử lý dở.
- **Theo dõi Consumer Lag / Queue Depth:** Độ dài hàng đợi và tuổi của message cũ nhất là chỉ số Saturation quan trọng nhất; dùng nó để autoscale worker (ví dụ KEDA) và cảnh báo.
- **Schema & tương thích:** Message sống lâu hơn code. Dùng schema có quản lý phiên bản (Avro/Protobuf + Schema Registry, hoặc JSON Schema) và chỉ thay đổi theo hướng tương thích ngược.

**Sai lầm thường gặp:** `ACK` trước khi xử lý xong · consumer không idempotent · không có DLQ · không theo dõi consumer lag · giả định thứ tự toàn cục.

---

### 10. Timeouts (Giới hạn thời gian chờ)

**Bản chất:** Ngưỡng thời gian tối đa mà một bên gọi chấp nhận chờ phản hồi từ một thao tác I/O hoặc dịch vụ khác trước khi chủ động hủy bỏ.

**Cơ chế hoạt động:** Bảo vệ tài nguyên của bên gọi (thread, socket, connection, bộ nhớ) khỏi bị treo vô thời hạn khi bên nhận gặp sự cố. **Không có timeout = timeout vô hạn** — và nhiều thư viện HTTP/DB client có mặc định là vô hạn hoặc rất dài.

**Góc nhìn thực chiến:**

- **Phân tách các loại Timeout:** Không dùng một con số chung. Cấu hình riêng:
  - *Connection Timeout:* thời gian thiết lập TCP/TLS — nên ngắn (khoảng 500ms–2s trong cùng datacenter).
  - *Read / Socket Timeout:* thời gian chờ tối đa giữa hai lần nhận dữ liệu. Lưu ý: nó **không giới hạn tổng thời gian** — một server trả từng byte chậm rãi vẫn có thể giữ kết nối rất lâu.
  - *Overall Request Deadline:* tổng thời gian tối đa cho toàn bộ thao tác, bao gồm cả các lần retry.
  - *Phía DB:* `statement_timeout`, `lock_timeout` (PostgreSQL), `max_execution_time` (MySQL) để truy vấn bị hủy cả ở phía server.
- **Chọn giá trị dựa trên dữ liệu:** Đặt timeout dựa trên độ trễ `p99`/`p99.9` thực đo của downstream cộng biên an toàn, không đoán mò. Timeout quá dài thì vô dụng; quá ngắn thì tự tạo lỗi giả.
- **Lan truyền Deadline (Deadline Propagation):** Ví dụ: người dùng chỉ chờ tối đa 2s ở Service A. A đã tiêu 1.5s cho các bước trước khi gọi B → B (và mọi lời gọi tiếp theo từ B tới C) **chỉ còn tối đa 0.5s**, trừ đi thời gian B tự xử lý. Nếu không lan truyền, C có thể chạy 5s để tính một kết quả mà người dùng đã bỏ đi từ lâu.
  - gRPC hỗ trợ sẵn (deadline được truyền qua header `grpc-timeout`).
  - HTTP không có header deadline chuẩn → tự định nghĩa (ví dụ `X-Request-Deadline` chứa thời điểm tuyệt đối hoặc thời gian còn lại) và truyền qua context nội bộ (`context.Context` trong Go, tương đương ở các ngôn ngữ khác).
  - Khi deadline hết, **hủy cả công việc đang chạy** (cancellation), không chỉ ngừng chờ.
- **Timeout phân tầng phải hợp lý:** Timeout của tầng ngoài phải lớn hơn tầng trong. Nếu gateway timeout 30s mà service nội bộ timeout 60s, service sẽ tiếp tục làm việc vô ích sau khi gateway đã trả lỗi.
- **Trạng thái bất định sau Timeout:** Khi một thao tác *ghi* bị timeout, bên gọi **không được mặc định là thất bại**. Server có thể đã xử lý xong nhưng phản hồi bị mất trên đường về. Kết quả thực sự là "không biết". Xử lý bằng cách:
  - Gọi API tra cứu trạng thái theo ID giao dịch, hoặc
  - Retry với cùng **Idempotency Key** (mục 12) để server tự loại bỏ trùng lặp.

**Sai lầm thường gặp:** Dùng timeout mặc định vô hạn của thư viện · chỉ đặt read timeout mà không có tổng deadline · timeout tầng ngoài nhỏ hơn tầng trong · coi timeout là thất bại chắc chắn.

---

### 11. Retries (Thử lại có kiểm soát)

**Bản chất:** Tự động thực hiện lại một thao tác khi gặp lỗi tạm thời (transient fault): rớt kết nối, nghẽn mạng ngắn, failover của DB, hoặc phản hồi `HTTP 502/503/504`.

**Cơ chế hoạt động:** Chỉ retry khi thỏa mãn **cả hai** điều kiện:

1. **Lỗi có khả năng tự hết:** lỗi kết nối, timeout, `502/503/504`, `429` (tuân theo `Retry-After`), `408`, lỗi serialization/deadlock của DB. Không retry các lỗi chắc chắn lặp lại: `400`, `401`, `403`, `404`, `409`, `422`, lỗi validate nghiệp vụ. `500` chung chung cần cân nhắc từng trường hợp.
2. **Thao tác an toàn để lặp lại:** thao tác đọc, thao tác lũy đẳng tự nhiên (`PUT`, `DELETE`), hoặc thao tác ghi có Idempotency Key (mục 12). Không tự động retry `POST` tạo giao dịch nếu không có cơ chế chống trùng.

**Góc nhìn thực chiến:**

- **Exponential Backoff + Jitter:** Retry ngay lập tức từ hàng nghìn client cùng lúc tạo ra **retry storm** (hiệu ứng dồn toa, tương tự *thundering herd*), đánh gục hẳn service đang chật vật. Tăng thời gian chờ theo cấp số nhân có trần, và ngẫu nhiên hóa:
  - **Full Jitter:** `sleep = random(0, min(cap, base × 2^attempt))` — phân tán tải tốt nhất theo phân tích của AWS.
  - Giới hạn số lần thử (thường 2–3 lần) và luôn nằm trong **tổng deadline** của request (mục 10).
- **Retry Budget — chống khuếch đại theo chiều sâu:** Trong chuỗi A → B → C, nếu mỗi tầng retry 3 lần (tổng 4 lần thử), một request lỗi ở C có thể bị khuếch đại thành $4 \times 4 = 16$ lần gọi tới C, và tăng theo cấp số nhân khi chuỗi dài hơn.
  - Chỉ retry ở **một tầng** (thường là tầng gần điểm lỗi nhất hoặc tầng biên), các tầng khác truyền lỗi lên.
  - Giới hạn tỷ lệ retry theo lưu lượng (ví dụ retry không vượt quá 10% số request thành công) để retry tự tắt khi downstream sập diện rộng.
- **Circuit Breaker (Ngắt mạch):** Khi tỷ lệ lỗi/timeout tới một dependency vượt ngưỡng (ví dụ > 50% trong cửa sổ 10 giây với số request tối thiểu nhất định), breaker chuyển sang **Open** — từ chối ngay các lời gọi mới (fail-fast hoặc trả fallback), cho downstream thời gian hồi phục. Sau một khoảng chờ, breaker chuyển sang **Half-Open**, cho một lượng nhỏ request thử nghiệm đi qua: thành công thì **Closed** trở lại, thất bại thì Open tiếp.
- **Bulkhead (Vách ngăn):** Tách pool thread/kết nối riêng cho từng dependency để một dependency chậm không chiếm hết tài nguyên dùng chung cho các dependency khác.
- **Fallback có chủ đích:** Khi thất bại, có thể trả dữ liệu cache cũ, giá trị mặc định, hoặc tắt bớt tính năng phụ (graceful degradation) — nhưng không được fallback âm thầm với các thao tác cần chính xác như thanh toán.

**Sai lầm thường gặp:** Retry ngay không có backoff · retry ở mọi tầng · retry `POST` không có idempotency · retry lỗi `4xx` · retry vượt quá deadline của người dùng.

---

### 12. Idempotency (Tính lũy đẳng)

**Bản chất:** Một thao tác được gọi là lũy đẳng nếu thực hiện nhiều lần với cùng đầu vào cho **cùng tác động lên trạng thái hệ thống** như thực hiện một lần. Ví dụ: người dùng bấm "Thanh toán" 3 lần do mạng lag, hệ thống chỉ trừ tiền đúng 1 lần, và cả 3 lần đều nhận về cùng một kết quả.

**Cơ chế hoạt động:**

- **Lũy đẳng tự nhiên:** `GET`, `PUT` (ghi đè toàn bộ), `DELETE` theo ngữ nghĩa HTTP; thao tác "đặt giá trị" (`SET status = 'PAID'`) thay vì "cộng dồn" (`balance = balance - 100`).
- **Lũy đẳng nhờ ràng buộc dữ liệu:** Dùng khóa tự nhiên với `UNIQUE` constraint (ví dụ `UNIQUE(order_id)` trên bảng `payments`, hoặc `message_id` đã xử lý của consumer).
- **Idempotency Key:** Client sinh một mã duy nhất cho mỗi *ý định giao dịch* (UUIDv4/UUIDv7) và gửi qua header `Idempotency-Key`. Server lưu khóa cùng trạng thái xử lý và phản hồi đã trả; các lần gửi lại nhận đúng phản hồi đó mà không xử lý lại. Quan trọng: client phải **giữ nguyên key khi retry** và sinh key mới cho giao dịch mới.

**Góc nhìn thực chiến:**

- **Xử lý trùng lặp đồng thời:** Hai request cùng key đến gần như cùng lúc — kiểm tra bằng `SELECT` rồi mới `INSERT` sẽ để cả hai lọt qua. Phải dùng thao tác nguyên tử ở tầng lưu trữ:
  - `INSERT INTO idempotency_keys (...) VALUES (...) ON CONFLICT DO NOTHING` rồi kiểm tra số dòng được chèn, hoặc
  - Redis `SET key "PROCESSING" NX EX 60`.
  - Request đến sau thấy trạng thái `PROCESSING` → trả `409 Conflict` (client chờ và thử lại), hoặc chờ ngắn để lấy kết quả của request đầu tiên.
- **Nhất quán giữa key và tác động nghiệp vụ:** Rủi ro lớn nhất là process chết *giữa* lúc đã trừ tiền và lúc ghi lại kết quả cho key. Cách an toàn nhất: ghi bản ghi idempotency và thay đổi nghiệp vụ **trong cùng một giao dịch DB**. Nếu bước nghiệp vụ gọi ra hệ thống ngoài (cổng thanh toán), truyền tiếp idempotency key cho hệ thống đó và thiết kế quy trình theo các bước có điểm khôi phục (recovery point), có job đối soát xử lý các key bị treo ở trạng thái `PROCESSING`.
- **Phạm vi của key:** Gắn key với chủ thể (`user_id`/`tenant_id` + key) và endpoint, để key của người dùng này không thể "va chạm" hoặc dò được kết quả của người dùng khác.
- **Kiểm tra toàn vẹn payload:** Lưu kèm hash (ví dụ SHA-256) của request body đã chuẩn hóa. Nếu client gửi lại cùng key nhưng nội dung khác (số tiền đổi từ `100` thành `500`), từ chối với `422 Unprocessable Entity` — thường là dấu hiệu lỗi logic phía client khi tái sử dụng key.
- **Lưu phản hồi nào?** Lưu và trả lại phản hồi của lần xử lý đầu tiên, kể cả phản hồi lỗi nghiệp vụ (`4xx`). Với lỗi hệ thống xảy ra trước khi có bất kỳ tác động nào, có thể xóa key để client retry được — quy ước này phải nhất quán và được ghi vào tài liệu API.
- **Vòng đời key:** Đặt thời hạn lưu (ví dụ 24 giờ cho thanh toán) bằng TTL hoặc job dọn dẹp để bảng không phình vô hạn. Thời hạn phải dài hơn cửa sổ retry tối đa của client.
- **Idempotency ở consumer:** Áp dụng cùng nguyên tắc cho message queue (mục 09): bảng `processed_messages(message_id)` với `UNIQUE`, ghi trong cùng giao dịch với thay đổi nghiệp vụ.

**Sai lầm thường gặp:** Kiểm tra trùng bằng `SELECT` rồi `INSERT` · lưu key và thay đổi nghiệp vụ ở hai giao dịch riêng · client sinh key mới mỗi lần retry · key không gắn với người dùng.

---

## Phần 4: Hạ tầng, Độ tin cậy & Khả năng quan sát

### 13. Load Balancing (Phân phối lưu lượng)

**Bản chất:** Phân phối lưu lượng từ client tới nhiều backend instance để tăng khả năng chịu tải (throughput) và tính sẵn sàng (High Availability), đồng thời cho phép triển khai/bảo trì từng node mà không gián đoạn dịch vụ.

**Cơ chế hoạt động:** Load Balancer là điểm tiếp nhận chung, liên tục **health check** các node phía sau, tự loại bỏ node lỗi và định tuyến request tới node khỏe. Bản thân LB cũng phải được triển khai dự phòng (nhiều node, nhiều availability zone, DNS/Anycast) để không trở thành điểm lỗi duy nhất (SPOF).

**Góc nhìn thực chiến:**

- **Cân bằng tải L4 (Transport) vs. L7 (Application):**
  - *L4 (AWS NLB, HAProxy TCP mode, IPVS):* chuyển tiếp theo IP/Port, không đọc nội dung HTTP → độ trễ cực thấp, chịu được số lượng kết nối rất lớn. Nhưng cân bằng **theo kết nối**, không theo request.
  - *L7 (AWS ALB, Nginx, Envoy, HAProxy HTTP mode):* đọc header, URL path, cookie để định tuyến thông minh (`/api/payments` vào cụm A, `/api/search` vào cụm B), thực hiện TLS termination, retry, chèn header `X-Forwarded-For`/`Forwarded`.
  - **Bẫy kết nối dài với L4:** gRPC/HTTP2 ghép nhiều request lên một kết nối lâu dài → LB L4 đưa toàn bộ lưu lượng của một client vào một backend, gây lệch tải nghiêm trọng. Dùng LB L7 hiểu HTTP/2, client-side load balancing, hoặc service mesh.
- **Thuật toán định tuyến:**
  - *Round Robin:* chỉ hiệu quả khi các request có chi phí tương đương và các node có cấu hình như nhau.
  - *Least Connections / Least Outstanding Requests:* phù hợp khi thời gian xử lý biến động lớn.
  - *Power of Two Choices (P2C):* chọn ngẫu nhiên 2 node rồi lấy node ít tải hơn — gần tối ưu, tránh được hiện tượng mọi LB cùng dồn vào một node "ít tải nhất" (herd behavior) khi có nhiều LB song song.
  - *Consistent Hashing:* khi cần định tuyến cùng một khóa (user, tenant) về cùng node để tận dụng cache cục bộ; chỉ di chuyển một phần nhỏ khóa khi thêm/bớt node.
- **Stateless là điều kiện để scale ngang:** Không giữ session/trạng thái trên bộ nhớ cục bộ của instance; đưa ra Redis/DB. Sticky session gây lệch tải, mất phiên khi node chết, và cản trở autoscaling.
- **Health Check đúng cách (Kubernetes làm ví dụ):**
  - `/health/live` (liveness): chỉ kiểm tra *bản thân process* còn hoạt động. **Không kiểm tra DB/Redis** — nếu không, DB chập chờn sẽ khiến Kubernetes restart toàn bộ pod hàng loạt.
  - `/health/ready` (readiness): node có sẵn sàng nhận traffic không (đã khởi động xong, đã warm-up). Cẩn trọng khi gắn chặt readiness vào dependency dùng chung: nếu DB gặp sự cố ngắn, *mọi* pod cùng chuyển sang unready → toàn bộ dịch vụ biến mất khỏi LB, thay vì trả lỗi có kiểm soát cho riêng các tính năng phụ thuộc DB.
  - `startupProbe` cho ứng dụng khởi động chậm để không bị liveness giết oan.
- **Graceful Shutdown & Connection Draining:** Khi deploy/scale down: nhận `SIGTERM` → báo unready → chờ LB ngừng gửi request mới → xử lý nốt request đang chạy → đóng kết nối DB/consumer gọn gàng → thoát. Thiếu bước này là nguyên nhân phổ biến của lỗi `502` mỗi lần deploy.
- **Bảo mật header:** Backend chỉ tin `X-Forwarded-For`/`X-Forwarded-Proto` từ LB tin cậy; LB nên ghi đè (không nối thêm) giá trị client gửi lên ở hop đầu tiên.

**Sai lầm thường gặp:** Liveness kiểm tra DB · không có graceful shutdown · dùng L4 cho gRPC · lưu session trong RAM instance.

---

### 14. Logging (Ghi nhận sự kiện)

**Bản chất:** Ghi nhận các sự kiện rời rạc trong quá trình vận hành kèm dấu thời gian và ngữ cảnh thực thi, phục vụ điều tra sự cố và debug. **Audit log** (ai làm gì, lúc nào, trên tài nguyên nào) là một loại log đặc biệt phục vụ bảo mật và tuân thủ, cần được tách riêng (xem bên dưới).

**Cơ chế hoạt động:** Xuất log có cấu trúc (**Structured Logging**, thường là JSON) với các trường chuẩn hóa — `timestamp` (UTC, ISO 8601), `level`, `service`, `env`, `version`, `trace_id`, `span_id`, `event`, `duration_ms`, `user_id`/`tenant_id` (nếu được phép) — thay vì chuỗi văn bản tự do khó truy vấn.

**Góc nhìn thực chiến:**

- **Correlation ID / Trace ID xuyên suốt:** Mọi request vào ở biên hệ thống được gắn W3C `traceparent` (hoặc `X-Request-ID`) và truyền qua mọi service nội bộ, kể cả qua message queue (trong header của message). Logger tự động gắn `trace_id` vào mọi dòng log, nhờ đó lọc theo một ID là gom được toàn bộ hành trình của một giao dịch, và nhảy được từ log sang trace (mục 15).
- **Dùng log level có kỷ luật:**
  - `ERROR`: cần con người can thiệp; `WARN`: bất thường nhưng hệ thống tự xử lý được; `INFO`: sự kiện nghiệp vụ quan trọng; `DEBUG`: chi tiết kỹ thuật, tắt trên production và bật động khi cần.
  - Log một lỗi **một lần** ở nơi xử lý nó, kèm stack trace — tránh log lặp lại ở mọi tầng khi exception được ném lên.
- **Bảo vệ dữ liệu nhạy cảm:** Không ghi mật khẩu, token, khóa API, số thẻ, thông tin cá nhân nhạy cảm ra log.
  - Phòng tuyến chính: **không log nguyên đối tượng** (request body, entity) — chỉ log các trường được chọn có chủ đích (allowlist).
  - Phòng tuyến phụ: bộ lọc tự động che (redaction/masking) ở tầng logger hoặc log pipeline.
  - Áp dụng phân quyền truy cập và thời hạn lưu trữ cho hệ thống log — log cũng là dữ liệu cần bảo vệ (GDPR, PDPL/Nghị định 13 ở Việt Nam).
- **Audit log tách biệt:** Audit log phải đầy đủ (không sampling), chống chỉnh sửa (append-only, WORM storage), có thời hạn lưu trữ theo yêu cầu tuân thủ, và thường được ghi bền vững (ví dụ ghi vào DB/outbox trong cùng giao dịch) chứ không chỉ đẩy ra `stdout`.
- **Hiệu năng ghi log:**
  - Ghi log đồng bộ ra đĩa/mạng dưới tải cao có thể làm nghẽn luồng xử lý. Trong môi trường container, ghi ra `stdout`/`stderr` để agent (Fluent Bit, Vector, OTel Collector) thu thập và vận chuyển.
  - Ghi bất đồng bộ (async appender) giảm độ trễ nhưng có thể **mất log khi process crash** hoặc buffer đầy — cấu hình rõ chính sách khi buffer đầy (chặn hay bỏ) và flush khi shutdown.
- **Kiểm soát chi phí:** Log là khoản chi lớn của observability.
  - Giữ 100% log `WARN/ERROR`; với log `INFO` của các request thành công lưu lượng cao, có thể **sampling** (ví dụ 1–10%) — nên sampling *theo trace_id* để giữ trọn vẹn log của cùng một request.
  - Không dùng log để đếm (thay bằng metrics, mục 15); đặt thời hạn lưu trữ theo tầng (nóng/ấm/lạnh).

**Sai lầm thường gặp:** Log văn bản tự do · thiếu trace_id · log nguyên request body · sampling cả audit log · log cùng một exception ở mọi tầng.

---

### 15. Observability (Khả năng quan sát hệ thống)

**Bản chất:** Năng lực suy luận ra trạng thái bên trong của hệ thống từ các tín hiệu nó phát ra, giúp trả lời *"Tại sao hệ thống đang chậm hoặc lỗi?"* — kể cả với những sự cố chưa từng lường trước. *Monitoring* trả lời câu hỏi đã biết trước ("CPU có cao không?"); *Observability* cho phép đặt câu hỏi mới khi điều tra.

**Cơ chế hoạt động — các loại tín hiệu bổ trợ cho nhau:**

1. **Metrics:** chỉ số tổng hợp theo chuỗi thời gian (RPS, tỷ lệ lỗi, phân phối độ trễ, độ dài hàng đợi). Rẻ, nhanh, phù hợp để **phát hiện** sự cố và kích hoạt cảnh báo.
2. **Traces (Distributed Tracing):** hành trình và thời gian tiêu tốn của một request qua từng service, truy vấn DB, cache. Phù hợp để **khoanh vùng** sự cố nằm ở đâu.
3. **Logs:** chi tiết ngữ cảnh của từng sự kiện. Phù hợp để **giải thích** nguyên nhân.
4. Bổ sung: **Continuous Profiling** (CPU/memory flame graph trên production) — thường được xem là tín hiệu thứ tư.

Giá trị thật nằm ở **khả năng liên kết chéo**: từ một điểm bất thường trên biểu đồ metric nhảy sang trace mẫu (qua *exemplars*), từ trace nhảy sang log có cùng `trace_id`. Ba "trụ cột" tách rời mà không liên kết được với nhau thì giá trị giảm đi rất nhiều.

**Góc nhìn thực chiến:**

- **Chọn đúng bộ chỉ số — ba mô hình bổ trợ nhau:**
  - **RED** (cho mỗi service/endpoint): **R**ate (lưu lượng), **E**rrors (tỷ lệ lỗi), **D**uration (phân phối độ trễ).
  - **USE** (cho mỗi tài nguyên — CPU, bộ nhớ, đĩa, connection pool, hàng đợi): **U**tilization (mức sử dụng), **S**aturation (mức độ dồn ứ/chờ đợi), **E**rrors.
  - **Four Golden Signals** (Google SRE): **Latency**, **Traffic**, **Errors**, **Saturation** — về cơ bản là RED cộng thêm Saturation.
  - Saturation thường là tín hiệu *báo trước* sự cố: thời gian chờ mượn connection, consumer lag, độ dài thread pool queue.
- **Độ trễ: dùng phân vị, đo bằng histogram:**
  - Giá trị trung bình che giấu trải nghiệm tệ của nhóm người dùng chậm nhất — theo dõi `p50` (điển hình) cùng `p95/p99` (đuôi). Một trang gọi 20 backend sẽ có rất nhiều người dùng gặp phải `p99` của ít nhất một backend.
  - **Không lấy trung bình các p99** từ nhiều instance — phép toán đó không có ý nghĩa thống kê. Thu thập dạng **histogram** rồi tính phân vị trên dữ liệu đã gộp.
  - Tách độ trễ của request thành công và thất bại (lỗi fail-fast có thể kéo độ trễ trung bình xuống, tạo cảm giác hệ thống "nhanh hơn").
- **Kiểm soát cardinality của metrics:** Không đưa `user_id`, `order_id`, URL đầy đủ vào label của metric — số chuỗi thời gian bùng nổ sẽ làm sập hoặc đội chi phí hệ thống metrics. Dùng route template (`/orders/{id}`). Dữ liệu cardinality cao thuộc về traces và logs.
- **SLI / SLO & cảnh báo theo Error Budget:**
  - **SLI** (Service Level Indicator): chỉ số đo trải nghiệm người dùng, ví dụ "tỷ lệ request thành công với độ trễ < 300ms".
  - **SLO** (Service Level Objective): mục tiêu cho SLI, ví dụ 99.9% trong 30 ngày → **error budget** là 0.1% (khoảng 43 phút "xấu" mỗi tháng).
  - Cảnh báo dựa trên **tốc độ tiêu thụ error budget (burn rate)** với nhiều cửa sổ thời gian (ví dụ burn rate 14.4× trong 1 giờ → gọi người trực ngay; burn rate thấp kéo dài → tạo ticket). Cách này giảm mạnh cảnh báo giả so với ngưỡng tĩnh.
  - Cảnh báo gọi người trực (page) nên dựa trên **triệu chứng người dùng gặp phải**; các chỉ số nguyên nhân như CPU/RAM dùng để chẩn đoán trên dashboard, không nên page lúc 3 giờ sáng chỉ vì CPU 80%. Mọi cảnh báo phải *actionable* và có runbook đi kèm.
- **Chuẩn hóa với OpenTelemetry (OTel):** Dùng SDK/auto-instrumentation và **OTel Collector** để thu thập metrics, traces, logs theo một chuẩn thống nhất (giao thức OTLP), tuân theo *semantic conventions* cho tên thuộc tính. Lợi ích: thay đổi backend lưu trữ (Prometheus/Mimir, Grafana Tempo/Loki, Jaeger, Datadog...) chủ yếu bằng cấu hình Collector, hạn chế phải sửa mã nguồn. Mức độ trưởng thành của từng tín hiệu khác nhau theo ngôn ngữ — kiểm tra trạng thái SDK trước khi áp dụng.
- **Chiến lược sampling cho tracing:**
  - Lưu 100% trace ở hệ thống lớn rất tốn kém. **Head-based sampling** (quyết định ngay khi request bắt đầu, ví dụ giữ 1%) rẻ và đơn giản, nhưng có thể đánh rơi chính những trace lỗi hoặc chậm.
  - **Tail-based sampling** (ví dụ `tail_sampling` processor của OTel Collector) giữ các span trong bộ nhớ một khoảng thời gian (`decision_wait`, thường vài giây đến vài chục giây) cho đến khi trace hoàn tất, rồi quyết định: trace có lỗi hoặc độ trễ vượt ngưỡng → giữ 100%; trace bình thường → giữ một tỷ lệ nhỏ làm mẫu đối chiếu.
  - **Điều kiện vận hành bắt buộc:** mọi span của cùng một trace phải về **cùng một Collector instance** — cần một tầng Collector phía trước dùng `loadbalancing` exporter định tuyến theo `trace_id`. Tầng tail sampling tốn bộ nhớ đáng kể, cần tính toán dung lượng theo lưu lượng span.
  - Có thể kết hợp: head sampling tỷ lệ cao ở SDK để giảm tải mạng, tail sampling ở Collector để giữ lại trace quan trọng.

**Sai lầm thường gặp:** Cảnh báo theo CPU thay vì triệu chứng · lấy trung bình độ trễ hoặc trung bình các p99 · đưa `user_id` vào label metric · tail sampling mà không định tuyến theo trace_id · không có SLO.

---

## Phụ lục: Checklist tự rà soát trước khi lên Production

**Bảo mật:**

- [ ] Định danh người dùng luôn lấy từ token/session, không từ payload.
- [ ] Mọi endpoint truy cập tài nguyên đều kiểm tra quyền sở hữu/tenant (chống IDOR/BOLA).
- [ ] Token có cơ chế thu hồi; cookie có `HttpOnly`, `Secure`, `SameSite` và có chống CSRF.
- [ ] Mật khẩu băm bằng Argon2id/bcrypt/scrypt; endpoint đăng nhập có rate limit.

**Dữ liệu:**

- [ ] Mọi cache key có TTL (kèm jitter); dữ liệu cá nhân có key riêng theo user/tenant.
- [ ] Truy vấn chính đã được kiểm tra bằng `EXPLAIN ANALYZE` trên dữ liệu có quy mô thực tế.
- [ ] Thao tác cập nhật số dư/tồn kho chống được Lost Update (cập nhật nguyên tử, khóa, hoặc version).
- [ ] Không có lời gọi mạng bên ngoài nằm trong giao dịch DB; sự kiện được publish qua outbox.
- [ ] Tổng kết nối (số pod tối đa × pool size) nhỏ hơn `max_connections` của DB.
- [ ] Mọi API danh sách có giới hạn `page_size`; bảng lớn dùng keyset pagination.

**Tương tác giữa các service:**

- [ ] Mọi lời gọi ra ngoài có connection timeout, read timeout và tổng deadline; deadline được lan truyền.
- [ ] Retry chỉ áp dụng cho lỗi tạm thời và thao tác lũy đẳng, có exponential backoff + jitter, chỉ ở một tầng.
- [ ] Có circuit breaker/bulkhead cho các dependency quan trọng.
- [ ] Endpoint tạo giao dịch hỗ trợ `Idempotency-Key`; consumer của queue là idempotent.
- [ ] Queue có DLQ, cảnh báo consumer lag và cảnh báo khi DLQ có message.

**Vận hành:**

- [ ] Service stateless; liveness không phụ thuộc dependency; có graceful shutdown.
- [ ] Log có cấu trúc, có `trace_id`, không chứa dữ liệu nhạy cảm; audit log tách riêng.
- [ ] Có dashboard RED/USE, đo độ trễ bằng histogram, không có label cardinality cao.
- [ ] Đã định nghĩa SLO và cảnh báo theo burn rate, mỗi cảnh báo có runbook.
