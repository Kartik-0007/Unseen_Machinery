# The Unseen Machinery – Where Intent Goes to Wait

The Unseen Machinery is an intelligent organisational request management system that streamlines request submission, approval routing, and tracking. It features automated workflows, request visibility, and fuzzy duplicate-person detection to improve efficiency, transparency, and decision-making.

A hackathon prototype for organisational request understanding, approval routing, request visibility and fuzzy duplicate-person detection.

## Requirements
- Python 3.10+
- MySQL Server 8+
- Internet connection for Bootstrap CDN (the app itself and NLP/name matching run locally)

## Setup

1. Extract the ZIP and open this folder in VS Code.
2. Create and activate a virtual environment:

   Windows:
   ```powershell
   py -m venv .venv
   .venv\Scripts\activate
   ```

3. Install packages:
   ```bash
   pip install -r requirements.txt
   ```

4. Copy `.env.example` to `.env` and set your MySQL username/password.

5. In MySQL Workbench or MySQL command line, execute:
   ```sql
   SOURCE path/to/the_unseen_machinery/database/schema.sql;
   ```
   Or open `database/schema.sql` in Workbench and execute it.

6. Start Flask:
   ```bash
   python app.py
   ```

7. Open `http://127.0.0.1:5000/setup-demo` and click **Create demo data**.

8. Sign in using one of the demo accounts:

   | Role | Email |
   |---|---|
   | Employee | employee@demo.com |
   | Approver | approver@demo.com |
   | Alternate approver | alternate@demo.com |
   | Administrator | admin@demo.com |

   Password for all: `Demo@123`

## Demo flows

### Request journey
- Sign in as employee and submit a request such as: "I need five laptops urgently for new employees joining next week."
- Sign in as the approver to review and approve/reject.
- Sign in as administrator to inspect requests and reassign to an available approver.

### Duplicate person detection
- Sign in as administrator.
- Open Person records.
- Try adding `Rahool Kumar` (existing sample record: Rahul Kumar).
- Review the fuzzy-match score and choose whether the records represent the same person.

## Important implementation notes
- MySQL access uses `mysql-connector-python` and parameterised SQL. Flask-SQLAlchemy/SQLAlchemy are not used.
- Request structuring is a lightweight local rule-based demonstration, not a trained AI model.
- Name similarity is a candidate-generation aid only. Similar names must be verified by an administrator; the system does not automatically merge people.
- This is a hackathon prototype, not a production-ready enterprise application. Configure secure secrets and review access controls before any real deployment.
- The app requires the MySQL schema to be imported before first use.