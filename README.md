# duely

A simple assignment planner for students: add assignments, plan which day you'll work on each one, and check them off.

- **Front end:** React + Vite (`src/`)
- **Back end:** Python Flask (`server/app.py`)
- **Database:** SQLite (`server/duely.db`, created on first run)

## Run it

Requires [Node.js](https://nodejs.org/) 20.19+ or 22.12+ and Python 3.9+.

```bash
npm install
pip install -r server/requirements.txt
```

Then start both halves, each in its own terminal:

```bash
npm run server   # Flask API on http://localhost:5000
npm run dev      # React app on http://localhost:5173
```

Open http://localhost:5173. Vite forwards every `/api` request to Flask.

## Build for production

```bash
npm run build
npm run server
```

Then open http://localhost:5000. Flask serves the built site from `dist/` as well as the API.

## API

| Method | Path                    | What it does                                   |
| ------ | ----------------------- | ---------------------------------------------- |
| GET    | `/api/assignments`      | All assignments, sorted by due date            |
| GET    | `/api/assignments/<id>` | One assignment                                 |
| POST   | `/api/assignments`      | Add one (`name`, `className`, `due` required)  |
| PATCH  | `/api/assignments/<id>` | Set `done` and/or `checked` (true/false)       |
| GET    | `/api/classes`          | Classes used so far, with their colors         |
