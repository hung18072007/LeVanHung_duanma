# VYRO Social Ecosystem

Nền tảng mạng xã hội Video ngắn, Hình ảnh, Sáng tạo tích hợp AI & Thương mại xã hội — xây dựng theo kiến trúc **Modular Monolith** (FastAPI + Next.js PWA + PostgreSQL/pgvector + Redis + S3/R2).

## Cấu trúc Monorepo

```text
vyro-social/
├── apps/
│   ├── api/                 # Python 3.12+ FastAPI Modular Monolith & ARQ Workers
│   └── web/                 # Next.js App Router + TypeScript + Tailwind + Framer Motion PWA
├── infra/
│   └── docker/              # Docker Compose, Caddy, Postgres init, MinIO bucket setup
├── .github/workflows/       # CI/CD pipelines (Lint, Typecheck, Tests, Build)
└── .env.example             # Biến môi trường mẫu
```

## Khởi chạy nhanh (Docker Compose)

```bash
cp .env.example .env
docker compose -f infra/docker/docker-compose.yml up -d --build
```
