# M3 Sprint Plan

## Sprint info
- Milestone: M3 System Completion, Reliability and Release
- Due: December 4, 2026 at 11:59 pm
- Team: Leo Cabral, Leyla Huseynova, Eleonora Ansella Kartono, Keenan Selbee
- Based on the [M3 design](../docs/m3-design.md)

## 1 Sprint goal

Finish the full flow
Checkout -> Order -> Delivery -> Completion -> Reports

Staff and admins can move orders through preparation, admins can manage deliveries and view reports, and customers can track or cancel their orders
Keep the M2 customer flow working and release the system as Docker images that run on a clean machine

## 2 Who does what

| Area | Main work | Owner | Needs |
| --- | --- | --- | --- |
| Orders and reliability | Order statuses, management queue, status changes and cancellation | Leyla | M2 orders, permissions and shopping storage |
| Deliveries | Delivery and driver records, assignment, tracking, dispatch and completion | Ansella | Order statuses and shopping storage |
| Reports, Docker and release | Admin reports, Docker setup, demo data and release images | Keenan | Order statuses, deliveries and a final reviewed commit |
| Frontend | Screens and API calls for orders, deliveries and reports | Leo | Backend endpoints and examples |

Each person leads their area but we can help each other with fixes and testing

Everyone updates their issues, tests, docs and provenance and helps review PRs

Leyla keeps the scrum notes, project board and submission PDF

## 3 Main tasks

### Leyla - orders and reliability

- add order statuses from placed through delivered, plus cancelled
- keep M2 shopping files loading with their carts and orders
- list accessible orders for assigned staff and admins
- move orders to preparing or ready and reject skipped or backward steps
- let the owning customer or an admin cancel a placed order and return 409 after that
- test permissions, invalid transitions and failed saves

### Ansella - deliveries

- add delivery and driver records and seeded drivers
- create one delivery for a ready order
- list drivers and assign an active driver
- let the owning customer, assigned staff or an admin track a delivery
- dispatch and complete deliveries and update the order in the same save
- test simultaneous delivery requests, invalid steps and failed completion saves

### Keenan - reports, Docker and release

- add revenue, top item and order count reports from saved order snapshots
- add Dockerfiles, Compose config and demo setup in `docs/milestone3/`
- seed demo customer, staff and admin accounts on an empty data volume
- tag the final commit and publish both Docker images
- update provenance

### Leo - frontend

- show customers their order status, delivery and cancel option while eligible
- show staff and admins the order and delivery actions their role allows
- connect the admin reports screen
- send auth headers and refresh after an update or conflict
- test the released images on a clean machine

## 4 Connecting the work

| Shared work | Plan |
| --- | --- |
| Order statuses | Leyla adds them first so deliveries, reports and the frontend use the same values |
| Saving orders and deliveries | Ansella and Leyla make sure both are saved together |
| Report data | Keenan uses saved order snapshots and counts every status |
| Frontend API calls | Backend owners share examples and help Leo fix connection problems |

Get order statuses ready first, then deliveries, then reports and the frontend
Use the shared storage lock and one backend worker
Drivers stay in `drivers.json`
Carts, orders and deliveries share `shopping.json`

Build the release from the exact commit that passed CI on `main`

Use feature branches and reviewed PRs
Fix review comments and get CI passing before merging

## 5 Things to watch

| Problem | What to do | Who |
| --- | --- | --- |
| Order and delivery get out of sync | Check every step first and save both together | Leyla and Ansella |
| Two delivery requests for one order | Check for an existing delivery under the lock and return 409 | Ansella |
| Frontend changes merged late | Review frontend fixes early and recheck them before the release | Leo, Keenan and Leyla |
| Release images do not match the code | Tag the commit that passed CI and build from it | Keenan |
| Images fail on another machine | Test the downloaded images on a clean machine and restart with the same data | Leo, Ansella as backup |
| Missing docs or evidence | Update docs and collect code, test, review and release links | Everyone |

## 6 When a task is done

Use this for each feature or fix

- [ ] meets the issue's acceptance criteria
- [ ] keeps route, service and repository work in the right place
- [ ] checks permissions and business rules in the backend
- [ ] passes the relevant tests using separate test data
- [ ] keeps saved data and links between records after restart
- [ ] has review feedback addressed and is merged
- [ ] works through the frontend and real API
- [ ] has docs and provenance updated

## Team communication

we discussed M3 during labs and kept in touch through Discord on daily basis
we used Discord to split the work, share progress, request PR reviews, discuss fixes and coordinate the release
main discussions covered order and delivery status rules, saving orders and deliveries together, frontend fixes, Docker testing and the remaining submission tasks
