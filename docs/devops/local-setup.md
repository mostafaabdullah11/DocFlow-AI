# DocFlow AI — Local PostgreSQL Setup

## Prerequisites
- Docker Desktop
- Docker Compose
- Git

## Environment Setup

1. Clone the repository.
2. Copy `.env.example` to `.env`.
3. Set your local PostgreSQL credentials.

Required variables:

```dotenv
POSTGRES_DB=docflow_db
POSTGRES_USER=docflow_user
POSTGRES_PASSWORD=your_local_password
```

Never commit `.env` or real credentials.

## Start the Database

```bash
docker compose up -d db
```

## Verify Database Health

```bash
docker compose ps
```

The database should report `healthy`.

## Database Connection

For pgAdmin, DBeaver, or another local PostgreSQL client:

- Host: `127.0.0.1`
- Port: `5432`
- Database: Value of `POSTGRES_DB`
- Username: Value of `POSTGRES_USER`
- Password: Value of `POSTGRES_PASSWORD`

## Stop the Database

```bash
docker compose down
```

The persistent volume is retained.

Do not use `docker compose down -v` unless intentionally removing data from a disposable environment.

## Troubleshooting

Check database logs:

```bash
docker compose logs db
```

Check the container status:

```bash
docker compose ps
```

## Verification Results

- PostgreSQL 16 started successfully.
- Container health check passed.
- SQL connection succeeded.
- Test data persisted after container restart.
