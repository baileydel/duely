# duely

A simple assignment planner for students: add assignments, plan which day you'll work on each one, and check them off.

- **Front end:** React + Vite (`src/`)
- **Back end:** Python Flask (`server/app.py`)
- **Database:** SQLite (`server/duely.db`, created on first run)
- **Microservices:** sorting, quotes, AI study guides and exports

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

## Microservices

Flask calls four small services over HTTP. Each one is its own repo; clone it, run `npm install`, then `node index.js`.

| Service | Port | What duely uses it for |
| ------- | ---- | ---------------------- |
| [Priority/Sorting](https://github.com/baileydel/Priority-Sorting-Microservice) | 3000 | Puts the assignment list in due date order (`POST /sortObjects`) |
| [Inspirational Quote](https://github.com/baileydel/inspirational-quote-service) | 3001 | The quote at the top of Due soon (`GET /quote?tag=`) |
| [AI Analysis](https://github.com/baileydel/ai-analysis-microservice) | 3002 | Writes an assignment's study guide as JSON: summary, steps, study materials and a time estimate (`POST /study-guide`). |
| Data Export | 3003 | Save a copy, the CSV or JSON file of every assignment (`POST /export`) |

The AI service needs an API key in its own `.env` file, see its README. A study guide is saved in the database as JSON.

duely still runs when a service is off: the list is sorted by Flask instead, the quote is left out, and Create study guide and Save a copy say their service isn't running.

Flask prints each request it sends to a service, and the response it gets back, in its terminal.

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
| POST   | `/api/guide`            | An AI study guide for details that aren't saved yet (`name`, `className`, `due`, `note`) |
| POST   | `/api/assignments/<id>/guide` | Has AI write its study guide, and saves it |
| GET    | `/api/quote?tag=`       | A quote for the tag (default `motivation`)     |
| GET    | `/api/export?format=`   | Every assignment as a file (`csv` or `json`)   |
| GET    | `/api/classes`          | Classes used so far, with their colors         |
