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
