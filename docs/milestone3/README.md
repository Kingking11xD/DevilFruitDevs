# Docker setup

Runs the frontend and backend with persistent demo data.

## Start the app

Use Docker with Compose v2 and Linux/amd64 containers. Put `backend-m3.tar`,
`frontend-m3.tar` and `docker-compose.yml` in the same folder. Start Docker and
make sure ports 8080 and 8000 are free.

From that folder:

```sh
docker load -i backend-m3.tar
docker load -i frontend-m3.tar
docker compose up -d --no-build --pull never --wait --wait-timeout 120
```

- **Website:** http://localhost:8080
- **Swagger:** http://localhost:8000/docs

No Python, Node.js or manual account setup is needed.

## Demo accounts

Password for all three accounts: **`milestone3demo`**

| Email | Role | Access |
| --- | --- | --- |
| `goku@email.com` | Customer | Cart, checkout and order history. Saved address: `123 Capsule Street`. |
| `vegeta@email.com` | Restaurant staff | Restaurant 1, Sushi kawa, and its menu. |
| `bulma@email.com` | Admin | All restaurants and menus; deliveries and reports when integrated. |

Sign in through **Captain's Log**. Staff and admins can enable **Fleet Admiral
Mode** under **Find Grub**. Register a separate customer to try registration or
deactivation.

Swagger uses a separate sign-in: call `POST /auth/login`, then paste the returned
`access_token` into **Authorize**, without adding `Bearer`.

## Try the app

1. Sign in as Goku and open a restaurant's menu under Find Grub.
2. Add an available item. Open Ship's Cargo to change quantities and check out.
3. Open Log Book to see the saved order.
4. Sign in as Vegeta or Bulma to try restaurant and menu management.

## Stop and restart

From the folder containing `docker-compose.yml`:

```sh
docker compose down
docker compose up -d --no-build --pull never --wait --wait-timeout 120
```

Accounts and orders stay saved in a Docker volume. Loading a newer image does not
reset existing data. Refreshing the website or restarting the backend requires
signing in again.

## Reset demo data

**This deletes all saved data for this Docker deployment**, then restores the
bundled demo accounts and starting data:

```sh
docker compose down --volumes
docker compose up -d --no-build --pull never --wait --wait-timeout 120
```

## Build and export images

Run from the **repository root**. Building needs internet access. Replace
`COMMIT_SHA` with the source commit from `git rev-parse HEAD`. Final submission
images should be built from the clean, assessed M3 commit.

```sh
docker build --platform linux/amd64 --build-arg VCS_REF=COMMIT_SHA -f docs/milestone3/Dockerfile.backend -t devilfruitdevs-backend:m3 .
docker build --platform linux/amd64 --build-arg VCS_REF=COMMIT_SHA -f docs/milestone3/Dockerfile.frontend -t devilfruitdevs-frontend:m3 .
```

Start the built images:

```sh
docker compose -f docs/milestone3/docker-compose.yml up -d --no-build --pull never --wait --wait-timeout 120
```

Export them:

```sh
docker save -o docs/milestone3/backend-m3.tar devilfruitdevs-backend:m3
docker save -o docs/milestone3/frontend-m3.tar devilfruitdevs-frontend:m3
```

Upload both archives and include their download links in the submission PDF.
Supply the matching Compose file. The archives are excluded from Git.
