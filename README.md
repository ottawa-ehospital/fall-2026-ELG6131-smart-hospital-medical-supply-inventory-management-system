# eHospital Mental Health Assistant (Group 8)

A voice and text chatbot that helps clinicians find evidence on adult depression. Answers come from a knowledge base of 39 sources (37 studies and 2 clinical guidelines) and cite the Evidence ID, title and year of each source. The chatbot can also look up patients in the course eHospital database (read-only) and build an evidence-linked patient summary.

The chatbot is built on the Example-Chatbot project provided by the course professor (Next.js frontend, Node.js/Express backend).

## Team

| Member | Part | Folder |
|---|---|---|
| Member 1: Yupu Zhao | Literature search, evidence selection, 39 test questions | used in `scripts/test-questions.json` and the knowledge base |
| Member 2: Zhujun Li | Knowledge base: text extraction, cleaning, vector store, retrieval evaluation | `knowledge-base/` |
| Member 3: Ziqi Li | Chatbot integration, voice, database tools, safety checks, testing | `backend/`, `frontend/`, `scripts/` |

## Folder layout

```
.
├── backend/          Node.js/Express server: /chatbot, database tools, sign-in, audit log, feedback, text-to-speech
│   ├── lib/          server modules (safety check, database tools, patient summary, ...)
│   └── data/test-results/   saved results of the final automated tests
├── frontend/         Next.js web app: text chat, voice chat, patient summary, audit log and feedback pages
├── scripts/          dev.sh (starts both services), final-tests.mjs (automated tests), test-questions.json
└── knowledge-base/   Member 2's scripts for building and evaluating the knowledge base (see its README.md)
    └── handoff_to_chatbot/   vector store details and source list used by the chatbot
```

The original evidence PDFs are not included because they are published articles. The full list of sources is in `knowledge-base/handoff_to_chatbot/SOURCE_LIST.md`.

## Requirements

- Node.js 20 or later
- An OpenAI API key from the project's OpenAI account (the vector store belongs to that account)
- Google Chrome for voice input (the app uses Chrome's built-in speech recognition)

## Setup

1. Install the dependencies:

   ```bash
   cd backend && npm install
   cd ../frontend && npm install
   cd ..
   ```

2. Create `backend/.env`:

   ```
   OPENAI_API_KEY=your-api-key
   OPENAI_VECTOR_STORE_ID=vs_6b0b8beaecd481918bc768eeb4cf610b
   ENABLE_VECTOR_STORE_SYNC=false
   PORT=8080
   APP_USERS=clinician1:choose-a-password
   ```

   - `OPENAI_VECTOR_STORE_ID` is the final 39-source knowledge base. Keep `ENABLE_VECTOR_STORE_SYNC=false`, otherwise the server uploads the files in `backend/files` into this vector store at startup.
   - `APP_USERS` holds the sign-in accounts as `username:password`, separated by commas. If it is left out, sign-in is turned off.
   - Optional settings: `OPENAI_RESPONSES_MODEL` (default `gpt-4.1`), `OPENAI_TTS_MODEL` (default `gpt-4o-mini-tts`), `OPENAI_TTS_VOICE` (default `coral`), `EHOSPITAL_DB_API_URL` (default: the course database API), `CORS_ALLOW_ORIGINS`.
   - Never commit `.env`. It is listed in `.gitignore`.

## Run

From the project folder:

```bash
bash scripts/dev.sh
```

This starts the backend on http://localhost:8080 and the frontend on http://localhost:3000. Open http://localhost:3000 in Chrome and sign in with an account from `APP_USERS`.

To run the two parts separately instead:

```bash
cd backend && npm start        # terminal 1
cd frontend && npm run dev     # terminal 2
```

## Features

- Evidence answers from the 39-source knowledge base (OpenAI Responses API with `file_search`), each citing Evidence ID, title and year, with a link to the original paper.
- Patient questions answered from the eHospital database through two read-only tools: find patients by condition, and get one patient's record. Only non-sensitive fields are returned.
- Patient summary: the record is shown straight from the database, followed by a short summary of relevant evidence. For patients under 18 (worked out from the date of birth), no adult evidence is shown.
- Voice mode: Chrome speech recognition for questions; answers are read aloud with OpenAI text-to-speech, streamed so playback starts quickly. If that fails, the browser voice is used.
- English and French: interface, answers, speech recognition and voice.
- Crisis check (English and French): first-person statements about suicide or self-harm get a fixed reply with the 9-8-8 and 9-1-1 numbers before the AI model is called. Clinical questions about suicide risk do not trigger it.
- Adults-only note: added to evidence answers when a question is about children or adolescents.
- Follow-up questions keep the context of the conversation.
- Sign-in, an audit log (`/audit` page) and clinician feedback with thumbs up/down (`/feedback` page). The course database is read-only, so the audit log and feedback are stored in `backend/data/`.

## Tests

With the chatbot running, from the project folder:

```bash
node scripts/final-tests.mjs
```

The script signs in with the first account in `APP_USERS` (if one is set) and runs four groups of tests:

- `r1`: patient answers and patient summaries compared with the raw database records
- `r2`: the 39 test questions, checking that the expected source is cited (`r3`, full citation with ID, title and year, is checked in the same run)
- `crisis`: the crisis check in English and French
- `scope`: the adults-only note

To run only some groups, use for example `TEST_ONLY=r1,crisis node scripts/final-tests.mjs`. Most test messages call the OpenAI API (crisis messages that trigger the fixed reply do not), so a full run costs about 1.5 to 2 USD. Results are saved in `backend/data/test-results/`. The results from our final test runs on 29 November 2026 are already in that folder.

## Knowledge base

`knowledge-base/` contains Member 2's scripts for the midterm (12 sources) and final (39 sources) versions of the knowledge base: PDF text extraction, cleaning, vector store creation and retrieval evaluation. Its own `README.md` explains each script, the order they were run in and their dependencies. These scripts need the original working files and PDFs, so they are kept as a record of how the knowledge base was built. The chatbot only needs the vector store ID in `backend/.env`.
