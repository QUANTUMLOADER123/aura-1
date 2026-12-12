# Базы данных и хранилища: каталог GitHub

Реальные данные GitHub API на момент сборки: 31 репозиториев. Звёзды отсортированы по популярности.

| Репозиторий | ★ | Язык | О чём |
|---|---:|---|---|
| `supabase/supabase` | 115 917 | TypeScript | The Postgres development platform. Supabase gives you a dedicated Postgres database to build your web  mobi… |
| `netdata/netdata` | 81 875 | Go | Full-stack observability · Metrics · Logs · Traces · Flows · Topology · Infrastructure · APM · NPM · DBM · … |
| `elastic/elasticsearch` | 79 485 | Java | Free and Open Source  Distributed  RESTful Search Engine |
| `grafana/grafana` | 78 505 | Go | The open and composable observability and data visualization platform. Visualize metrics  logs  and traces … |
| `redis/redis` | 77 933 | C | For developers  who are building real-time data-driven applications  Redis is the preferred  fastest  and m… |
| `prometheus/prometheus` | 68 408 | Go | The Prometheus monitoring system and time series database. |
| `minio/minio` | 61 213 | Go | MinIO is a high-performance  S3 compatible object store  open sourced under GNU AGPLv3 license. |
| `meilisearch/meilisearch` | 60 197 | Rust | A lightning-fast search engine API bringing AI-powered hybrid search to your sites and applications. |
| `ClickHouse/ClickHouse` | 51 516 | C++ | ClickHouse® is a real-time analytics database management system |
| `milvus-io/milvus` | 46 853 | Go | Milvus is a high-performance  cloud-native vector database built for scalable vector ANN search |
| `apache/spark` | 44 770 | Scala | Apache Spark - A unified analytics engine for large-scale data processing |
| `duckdb/duckdb` | 43 929 | C++ | DuckDB is a high-performance analytical database system |
| `qdrant/qdrant` | 36 006 | Rust | Qdrant - High-performance  massive-scale Vector Database and Vector Search Engine for the next generation o… |
| `apache/kafka` | 34 473 | Java | Apache Kafka - A distributed event streaming platform |
| `influxdata/influxdb` | 31 859 | Rust | Scalable datastore for metrics  events  and real-time analytics |
| `chroma-core/chroma` | 29 867 | Rust | Search infrastructure for AI |
| `mongodb/mongo` | 28 743 | C++ | The MongoDB Database |
| `typesense/typesense` | 27 230 | C++ | Open Source alternative to Algolia + Pinecone and an Easier-to-Use alternative to ElasticSearch ⚡ 🔍 ✨ Fast … |
| `apache/flink` | 26 518 | Java | Apache Flink |
| `pgvector/pgvector` | 24 012 | C | Open-source vector similarity search for Postgres |
| `timescale/timescaledb` | 23 961 | C | A time-series database for high-performance real-time analytics packaged as a Postgres extension |
| `neondatabase/neon` | 23 491 | Rust | Neon: Serverless Postgres. We separated storage and compute to offer autoscaling  code-like database branch… |
| `postgres/postgres` | 23 173 | C | Mirror of the official PostgreSQL GIT repository. Note that this is just a *mirror* - we don't work with pu… |
| `apache/arrow` | 17 491 | C++ | Apache Arrow is the universal columnar format and multi-language toolbox for fast data interchange and in-m… |
| `weaviate/weaviate` | 16 994 | Go | Weaviate is an open-source vector database that stores both objects and vectors  allowing for the combinati… |
| `opensearch-project/OpenSearch` | 14 140 | Java | 🔎 Open source distributed and RESTful search engine. |
| `apache/druid` | 14 104 | Java | Apache Druid: a high performance real-time analytics database. |
| `mysql/mysql-server` | 12 543 | C++ | MySQL Server  the world's most popular open source database  and MySQL Cluster  a real-time  open source tr… |
| `sqlite/sqlite` | 11 368 | C | Official Git mirror of the SQLite source tree |
| `apache/cassandra` | 10 176 | Java | Open source transactional distributed database. Linear scalability and proven fault-tolerance on commodity … |
| `planetscale/vtprotobuf` | 1 149 | Go | A Protocol Buffers compiler that generates optimized marshaling & unmarshaling Go code for ProtoBuf APIv2 |

## Когда что брать

- **`postgres/postgres`** — дефолтная реляционная БД: JSONB, полнотекст, расширения.
- **`pgvector/pgvector`** — векторный поиск внутри Postgres — RAG без отдельной БД.
- **`redis/redis`** — кэш, сессии, очереди, rate limiting.
- **`duckdb/duckdb`** — аналитика in-process по Parquet/CSV — без кластера.
- **`clickhouse/clickhouse`** — аналитика на больших объёмах, колоночное хранение.
- **`meilisearch/meilisearch`** — поиск с опечатками и релевантностью из коробки.
- **`qdrant/qdrant`** — векторная БД для RAG/семантического поиска.
