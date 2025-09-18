## Running the associated services 

```bash
docker compose up -d --build
```


## Running tests

```bash
docker compose run --rm api bash -lc "pytest -q /app/api/tests"
```

## Entra ID Mapping

Entra ID (production): Replace `X-Mock-User` with JWT validation. Register the API in Entra ID, define app roles (`Manager`, `Venue_A_Reader`, `Venue_B_Reader`), assign users/groups, and validate `Authorization: Bearer <token>` in FastAPI. Verify issuer `(https://login.microsoftonline.com/{tenant}/v2.0)`, audience (your Application ID URI), and read `roles` claim to derive `allowed_venues`. Libraries: `python-jose` / `authlib`. Cache JWKS; enforce exp/nbf
