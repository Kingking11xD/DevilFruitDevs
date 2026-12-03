# Cosc 310 DevilFruitDevs

Food Delivery Application\
Team Name: DevilFruitDevs\
Python Version Requirement: 3.10 or above

**Docker deployment:** See [the Docker guide](docs/milestone3/README.md) for loading
the supplied frontend/backend images, starting the app, demo credentials and
checking persistent data.

**Set up from project root:**\
Virtual environment setup: python -m venv .venv \
.venv\Scripts\Activate.ps1\
**Once virtual environment is set up type in CLI:** \
pip install -r requirements.txt\
**If powershell won't run the scripts, run:**\
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass # (current powershell session)\
Then retry the activation command above.

**Start application from project root:**\
python -m uvicorn main:app --reload\
After running the application open another terminal\
cd frontend \
npm ci \
npm run dev

The frontend requires Node.js and npm. Open `http://localhost:5173`, the frontend origin allowed by the backend. See [frontend setup and current features](frontend/README.md).

**API endpoints:**   
Health check: `http://127.0.0.1:8000/health`  
Restaurant list: `http://127.0.0.1:8000/restaurants`  
API documentation: `http://127.0.0.1:8000/docs`

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/health` | Check that the API is running |
| GET | `/restaurants` | View all restaurants with optional name search and cuisine filtering |
| GET | `/restaurants/{restaurant_id}` | View the details of a restaurant by ID |
| POST | `/restaurants` | Create a new restaurant as an admin |
| PATCH | `/restaurants/{restaurant_id}` | Update a restaurant as an admin or assigned restaurant staff |
| GET | `/restaurants/{restaurant_id}/menu-items` | Browse a restaurant's menu |
| GET | `/restaurants/{restaurant_id}/menu-items/{item_id}` | View one menu item |
| POST | `/restaurants/{restaurant_id}/menu-items` | Add a menu item as an admin or assigned restaurant staff |
| PATCH | `/restaurants/{restaurant_id}/menu-items/{item_id}` | Update a menu item, including availability and active status |
| POST | `/customers` | Register a customer account |
| POST | `/auth/login` | Sign in and receive a session token |
| GET | `/auth/me` | View your signed-in account, role and restaurant assignments |
| GET | `/customers/me` | View your profile |
| PATCH | `/customers/me` | Update your name |
| PATCH | `/customers/me/address` | Update your delivery address |
| POST | `/customers/me/deactivate` | Deactivate your account |
| POST | `/customers/me/cart` | Create a cart or return your active cart |
| GET | `/customers/me/cart` | View your active cart and backend-calculated totals |
| POST | `/customers/me/cart/items` | Add a menu item and quantity |
| PATCH | `/customers/me/cart/items/{item_id}` | Set an item's quantity |
| DELETE | `/customers/me/cart/items/{item_id}` | Remove an item |
| DELETE | `/customers/me/cart/items` | Clear the cart |
| POST | `/carts/{cart_id}/checkout` | Place an order using the displayed total as `expected_total` |
| GET | `/orders` | View your order history |
| GET | `/orders/{order_id}` | View one of your saved orders |
| GET | `/management/orders` | View the orders you manage as restaurant staff or an admin |
| PATCH | `/orders/{order_id}/status` | Move an order to preparing or ready as assigned staff or an admin |
| POST | `/orders/{order_id}/cancel` | Cancel a placed order as its customer or an admin |
| POST | `/orders/{order_id}/delivery` | Create a pending delivery for a ready order as an admin |
| GET | `/orders/{order_id}/delivery` | View delivery information as the owning customer, assigned restaurant staff or an admin |
| GET | `/drivers` | View all seeded drivers and their active status as an admin |
| PATCH | `/deliveries/{delivery_id}/driver` | Assign an active driver to a pending delivery as an admin |
| PATCH | `/deliveries/{delivery_id}/status` | Dispatch or complete a delivery as an admin |
| GET | `/reports/revenue` | View revenue by restaurant as an admin |
| GET | `/reports/top-items` | View most-ordered items from delivered orders as an admin |
| GET | `/reports/order-counts` | View counts for all order statuses as an admin |
| GET | `/docs` | View the FastAPI API documentation |

**Registration and sign-in:**

Try both endpoints at `http://127.0.0.1:8000/docs`.

- `POST /customers` takes a name, email and password. Passwords must be 12 to 128 characters and are saved as hashes.
- `POST /auth/login` takes an email and password and returns a session token.

Send the token with protected requests:

    Authorization: Bearer <token>

Tokens expire after 30 minutes. Restarting the backend clears them, so users must sign in again. Saved accounts remain. Run one backend process.

Cart, checkout and order history endpoints require an active customer and only access that customer's data. Set a delivery address before checkout. Missing or invalid authentication returns 401; inactive accounts or disallowed roles return 403. Another customer's cart or order returns 404.

Checkout rechecks current prices and availability. A changed total returns 409 so the customer can review it; retrying a completed checkout returns the existing order with 200 instead of creating a duplicate.

Order management requires an active admin or restaurant staff account. `GET /management/orders` returns every order for admins and only orders for assigned restaurants for staff, oldest first. `PATCH /orders/{order_id}/status` takes `{"status": "preparing"}` or `{"status": "ready"}` and moves an order one step: placed to preparing, then preparing to ready. Skipped, repeated or backward steps, and changes to dispatched, delivered or cancelled orders, return 409 and leave the order unchanged. Another restaurant's order returns 404, the same as a missing order. Only the status changes; saved items, prices, names and address stay as they were at checkout. Customers get 403.

`POST /orders/{order_id}/cancel` cancels an order while it is still placed. The customer who placed it or an admin can cancel; restaurant staff get 403 and another customer's order returns 404. Once an order is preparing or later, cancelling returns 409 and the order is unchanged. Cancelled orders stay in order history with their saved details, count under `cancelled` in order-count reports and are left out of revenue and top items.

Order statuses follow `placed -> preparing -> ready -> out_for_delivery -> delivered`. Only a placed order can be cancelled. Delivered and cancelled orders are final. The rules are in `app/services/order_lifecycle.py`; any code that changes an order's status should use `check_order_transition` inside the same locked write.

Delivery creation requires an active admin and an order with ready status. A new delivery starts as pending with no assigned driver, and the order remains ready. Missing orders return 404. Orders that are not ready or already have a delivery return 409.

Driver listing requires an active admin and returns all seeded drivers with their ID, name and active status. Only active drivers are eligible for assignment. An empty driver dataset returns an empty list. Driver listing does not modify saved data. Storage failures return 500.

Driver assignment requires an active admin and a request body containing a positive integer `driver_id`. The driver must be active, the delivery must be pending, and the associated order must be ready. A successful assignment returns 200, changes the delivery status to assigned and leaves the order ready. Missing deliveries or drivers return 404. Ineligible assignments return 409. Invalid request data returns 422 and storage failures return 500. Failed assignments leave saved data unchanged.

Delivery dispatch requires an active admin and a request body containing `{"status": "out_for_delivery"}`. The delivery must be assigned with a driver, and the associated order must be ready. A successful dispatch returns 200 and changes both the delivery and order statuses to out_for_delivery in a single atomic write. The assigned driver and other saved data remain unchanged. Missing deliveries return 404. Ineligible deliveries or orders return 409. Invalid request data returns 422, and storage failures or malformed saved records return 500. Failed dispatches leave both records unchanged.

To complete a delivery, an administrator sends `{"status": "delivered"}` to `PATCH /deliveries/{delivery_id}/status`. Both the delivery and its associated order must have `out_for_delivery` status. Their statuses are updated to `delivered` in a single atomic write, preserving the historical order snapshot and driver assignment. Completed deliveries and orders remain available for retrieval. Invalid transitions are rejected, and failed updates leave both records unchanged. Missing deliveries return 404, ineligible deliveries or orders return 409, invalid request data returns 422, and storage failures return 500.

Delivery retrieval is available to the owning customer, assigned restaurant staff and active admins. A successful request returns 200 with the delivery ID, order ID, driver ID (null if unassigned) and delivery status. Delivery information remains available after completion. Missing or invalid authentication returns 401, and inactive accounts return 403. Missing or inaccessible orders and missing deliveries return 404. Invalid order IDs return 422, and storage failures return 500. Retrieving delivery information does not modify saved data.

Restaurant and menu browsing is public. Restaurant creation requires an active admin. Restaurant updates and menu changes require an active admin or assigned restaurant staff. `GET /auth/me` accepts any active account role and returns the signed-in account and its restaurant assignments without password hashes.

For a local demo, activate your Python environment, stop any running backend, and run from the project root:

```powershell
python setup_demo_account.py --demo
```

Use this instead of the normal backend startup command. It prepares data in `.devilfruitdevs-demo` inside your user folder and starts the backend automatically. Missing shopping storage starts with empty carts, orders, and deliveries. Seeded drivers are copied into the demo data folder if the driver file is missing. Existing data is preserved. No `DATA_DIR` setup is needed. Start the frontend in a second terminal using the commands above.

On the first run, choose a 12-128 character password and enter it twice. Password typing shows stars on Python 3.14+ and stays hidden on older versions. Open `http://127.0.0.1:8000/docs` and use `POST /auth/login` with `bulma@email.com` (admin) or `vegeta@email.com` (restaurant user) and that password. Vegeta is assigned to the first restaurant in the demo data.

Later runs keep existing data and passwords. Press Ctrl+C to stop. For custom account options, run `python setup_demo_account.py --help`. Public registration still creates customers only.

You can also sign in through the frontend's Captain's Log. Signed-in users can look up order deliveries under Snail Delivery, while admins can also create pending deliveries for ready orders, assign active drivers, and view revenue, top items, and order status counts under Fleet Reports. Admins and staff can enable Fleet Admiral Mode under Find Grub; available controls follow their role and restaurant assignments. See the [frontend guide](frontend/README.md) for the customer and management flows. Refreshing the frontend requires signing in again.

For permissions routes can use `Depends(get_current_admin)` or `Depends(get_restaurant_manager)` from `app/api/dependencies.py`. Services can use `require_owner(account, customer_id)` from `app/services/permissions.py`. Map ownership failures to 404. Invalid tokens return 401 and blocked access returns 403.

**Admin reports:**

Reports require an active admin and read saved orders without changing them.
Revenue and top items count delivered orders only; status counts include all six
statuses, including cancelled, with zeros where needed. Empty reports return `[]`
or zero counts. Saved names and prices are used, so later menu edits do not change
the results. See `/docs` for response fields and sorting rules.

**Data storage:**  
Restaurants are saved in `data/restaurants.json`, menus in `data/menu_items.json`, accounts in `data/accounts.json`, and carts, orders and deliveries together in `data/shopping.json`. Seeded drivers are stored in `data/drivers.json`. The included accounts file starts as an empty JSON list. To change the folder before starting the app:

```powershell
$env:DATA_DIR = "C:\path\to\data"
```

The selected folder must already contain the required JSON files. For a new accounts file, use `[]`; an empty shopping file uses `{"carts": [], "orders": [], "deliveries": []}`. Existing M2 shopping files without a deliveries field are still supported. Do not replace existing data. Missing or invalid files cause an error instead of resetting saved data.

**Run tests from project root with the virtual environment active:**\
python -m pytest -v

**Project structure:**
```text
root/
├── .github/
│   ├── ISSUE_TEMPLATE/
│   └── workflows/
├── app/
│   ├── api/
│   │   └── routes/ (API endpoints)
│   ├── services/ (Business rules & application logic)
│   ├── repositories/ (JSON file access)
│   │   └── json_store.py (Shared JSON storage)
│   └── schemas/ (Pydantic data models)
├── main.py (FastAPI application)
├── data/ (Saved application data)
│   ├── accounts.json
│   ├── restaurants.json
│   ├── menu_items.json
│   ├── drivers.json
│   └── shopping.json
├── docs/
│   ├── m1-design.md
│   ├── m2-design.md
│   └── PROVENANCE.md
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── api/
│   │   │   ├── client.ts
│   │   │   ├── deliveries.ts
│   │   │   ├── reports.ts
│   │   │   └── restaurants.ts
│   │   ├── assets/
│   │   │   └── react.svg
│   │   ├── components/
│   │   │   ├── DeliveriesPanel.tsx
│   │   │   └── ReportsPanel.tsx
│   │   ├── types/
│   │   │   ├── delivery.ts
│   │   │   ├── report.ts
│   │   │   └── restaurant.ts
│   │   ├── App.css
│   │   ├── App.tsx
│   │   ├── CartApp.tsx
│   │   ├── CustomerApp.tsx
│   │   ├── MenuApp.tsx
│   │   ├── OrdersApp.tsx
│   │   ├── index.css
│   │   ├── main.tsx
│   │   └── vite-env.d.ts
│   ├── .gitignore
│   ├── README.md
│   ├── eslint.config.js
│   ├── index.html
│   ├── package-lock.json
│   ├── package.json
│   ├── tsconfig.app.json
│   ├── tsconfig.json
│   ├── tsconfig.node.json
│   └── vite.config.ts
├── tests/ (Automated tests)
├── scrum/ (Team coordination)
│   └── team-agreement.md
├── .gitignore
├── requirements.txt
├── pyproject.toml
└── README.md
```
