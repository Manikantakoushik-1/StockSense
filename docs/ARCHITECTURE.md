# Architecture and data model

## Logical architecture

```mermaid
flowchart TD
    B[React / TypeScript browser] --> N[Nginx on 127.0.0.1:8080]
    N --> F[FastAPI REST API v1]
    F --> T[JWT + session validation + dataset ownership]
    T --> I[Ingestion and validation]
    T --> A[Sales analytics]
    T --> V[Inventory]
    T --> P[Marketing]
    T --> K[Business insights]
    T --> Q[Persistent forecast submission and polling]
    I --> S[Raw CSV upload mount]
    I --> D[(PostgreSQL 18)]
    A --> D
    V --> D
    P --> D
    K --> A
    K --> V
    K --> P
    K --> M[Random Forest service]
    Q --> D
    W[Forecast worker] --> D
    W --> M
    M --> R[(Redis cache for standalone forecasts)]
```

Business insights directly calls the model for up to three products; its synchronous signals are not routed through the worker or the standalone forecast cache. The diagram represents dependencies, not a guarantee of parallel execution. PostgreSQL is authoritative; Redis is disposable. Uploaded CSVs are local storage outside the immutable image, with portable filename references. Backend endpoints enforce owner scope even for administrators.

## Entity relationship diagram

```mermaid
erDiagram
    USERS ||--o{ AUTH_SESSIONS : owns
    USERS o|--o{ DATASETS : owns
    USERS ||--o{ FORECAST_JOBS : submits
    DATASETS ||--o{ SALES_RECORDS : contains
    DATASETS ||--o{ INVENTORY_ITEMS : contains
    DATASETS ||--o{ INVENTORY_POLICIES : configures
    DATASETS ||--o{ INVENTORY_MOVEMENTS : records
    DATASETS ||--o{ FORECAST_JOBS : scopes
    USERS {
        string id PK
        string username UK
        string password_hash
        string role
        boolean active
    }
    AUTH_SESSIONS {
        string id PK
        string user_id FK
        datetime expires_at
    }
    DATASETS {
        string id PK
        string owner_id FK
        string content_sha256
        string storage_path
        date date_min
        date date_max
    }
    SALES_RECORDS {
        int id PK
        string dataset_id FK
        date transaction_date
        string transaction_id
        string product_id
        float quantity
        float unit_price
        float unit_cost
        float revenue
    }
    INVENTORY_ITEMS {
        int id PK
        string dataset_id FK
        string product_key
        float on_hand_quantity
        float reserved_quantity
        float on_order_quantity
    }
    INVENTORY_POLICIES {
        int id PK
        string dataset_id FK
        string product_key
        int lead_time_days
        float service_level
        int review_period_days
    }
    INVENTORY_MOVEMENTS {
        int id PK
        string dataset_id FK
        string product_key
        float quantity_delta
        float quantity_before
        float quantity_after
        string movement_type
    }
    FORECAST_JOBS {
        string id PK
        string owner_id FK
        string dataset_id FK
        string product
        int horizon_days
        string state
        int attempts
        datetime lease_until
    }
```

The dataset ownership FK is nullable only for previously unassigned legacy datasets. `(owner_id, content_sha256)` is unique for owned datasets. Inventory joins use dataset + product key, not a global product ID. The diagram shows application tables (Alembic also tracks schema revision separately).

## Forecast sequence

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as FastAPI
    participant D as PostgreSQL
    participant W as Worker
    participant C as Redis
    U->>A: POST forecast job (JWT)
    A->>D: Check owner and insert or reuse active job
    A-->>U: 202 job ID
    W->>D: Claim row (SKIP LOCKED) and lease
    W->>C: Lookup scoped cache key
    alt cache miss or Redis unavailable
        W->>D: Query historical observations
        W->>W: Engineer lag features and train model
        W->>C: Store result if available
    end
    W->>D: Persist result for matching lease
    U->>A: Poll job ID (JWT)
    A->>D: Read owned job
    A-->>U: Completed result / failure
```

## Deployment network

The web service belongs to both edge and private networks; only its loopback port is published. The API, migration process, worker, PostgreSQL and Redis share the private network. In release mode the browser uses `/api/v1` on the same origin. Existing development mode retains separate localhost ports and CORS.
