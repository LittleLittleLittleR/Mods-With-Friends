# Mods With Friends

Mods With Friends plans NUS timetables so that friends can attend classes together.

**Try it: [mods-with-friends-three.vercel.app](https://mods-with-friends-three.vercel.app)** (no account needed)

![Three friends' settings, four timetable options and the shared weekly timetable](docs/images/page.png)

## Why use it

Finding a tutorial slot that suits you is easy. Finding one that suits you and three friends, each with different modules, means comparing dozens of combinations by hand. This app does that comparison. Friends enter their modules once, and it finds up to four timetables in which they share as many classes as it can arrange.

It is for NUS students who plan a semester with friends. It also works for one person who wants a timetable without clashes.

## What it does

- **Shares classes.** Friends who take the same module are placed in the same lectures, tutorials and labs where everyone still fits. Sharing never costs anyone a module.
- **Respects your week.** Each friend chooses class days, a start time and an end time, as a preference or as a strict rule. **Set Lunch** keeps lunch free.
- **Lets you skip lectures.** Lectures you do not go to stay visible, marked "Not going", but never limit your timetable.
- **Explains itself.** Each option says what it is good at, such as "Fewest days". Notes say why a module was left out or a preference was missed.
- **Opens in NUSMods.** Each friend's timetable has an NUSMods link.

It covers semesters 1 and 2 of academic year 2026/2027, for up to 10 friends with up to 15 modules each. It does not register you for classes, and it does not know which classes still have vacancies.

The [user guide](docs/user-guide.md) explains every setting and result.

## Run it on your computer

You need [Python 3.13](https://www.python.org/downloads/), [Node.js 22.12 or later](https://nodejs.org/) and an internet connection, because module data comes from NUSMods.

1. Start the backend:

   ```
   cd backend
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements-dev.txt
   uvicorn main:app --reload
   ```

   On Windows, use `venv\Scripts\activate` instead of the `source` line.

2. In a second terminal, start the web page from the top folder of the repo:

   ```
   cd frontend
   npm install
   npm run dev
   ```

3. Open <http://localhost:5173>.

## Work on the code

The backend is written in Python with FastAPI. The web page uses React, TypeScript, Vite and Tailwind CSS. The [developer guide](docs/developer-guide.md) covers the design, the planning algorithm, the API, testing and deployment.

Class data comes from the [NUSMods API](https://api.nusmods.com/v2/). This project is not affiliated with NUS or NUSMods.
