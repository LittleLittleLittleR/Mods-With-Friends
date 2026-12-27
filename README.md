# Mods-With-Friends

Plans NUS timetables so that friends can attend classes together.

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
- Every colour is set in `src/index.css`.
- Set `VITE_API_URL` if the backend is not at `http://localhost:8000`, and add the page's address to `allow_origins` in `backend/main.py`.
