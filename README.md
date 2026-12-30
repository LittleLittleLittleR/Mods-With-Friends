# Mods-With-Friends

Plans NUS timetables so that friends can attend classes together.

Each friend can choose class days and hours. By default these are preferences: the planner follows them when that costs no module and no class with friends, and says why when it cannot. Set to "Must", they are always kept, even if a module is left out.

Each module has a "Lectures" switch. Turn it off to skip that module's lectures, for example to watch the recordings. Skipped lectures stay in the timetable, marked "Not going", but they never limit the plan or count as a day with classes. Each lecture also shows which friends go and which do not.

## Backend

```
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn main:app --reload       # try it at http://localhost:8000/docs
pytest                          # run the tests
```

## Web page

Start the backend first, then in a second terminal:

```
cd frontend
npm install
npm run dev                     # open http://localhost:5173
npm test                        # run the tests
npm run build                   # check types and build into dist/
```

- Built with React, TypeScript, Vite, Tailwind CSS and shadcn/ui components (`src/components/ui`).
- Every colour is set in `src/index.css`, for the light and the dark theme. The page is dark until the visitor switches.
- What visitors enter is kept in their own browser (`src/lib/entries.ts`), so it survives a refresh. Timetables are not kept: search again to see them. **Clear all** removes everything.
- `npm run dev` sends requests under `/api` to the backend at `http://localhost:8000`.

## Deployment

`vercel.json` deploys both parts as one Vercel project: addresses under `/api` go to the backend, and all others to the web page. Merging into `main` deploys the new version. In Vercel, the project uses the framework preset "Services" and the top folder of the repo as its root directory. It needs no environment variables.
