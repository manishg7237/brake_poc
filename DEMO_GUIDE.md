# Demo & Verification Guide (vehicle-first workflow)

## The workflow the application enforces
```
Step 1  Vehicle registration   (first and only screen until done)
Step 2  Vehicle context initialisation  (backend: validate manual coverage → applicable specs → load brake rules → persist context)
Step 3  Vehicle dashboard      (Ask the Brake Manual | Maintenance Recommendations | Brake Troubleshooting | Source Explorer | System Status)
Step 4  Context-aware use      (no vehicle details are ever re-entered; missing information is requested inline)
```
Enforcement is in **both** layers: the React app renders no dashboard route until a covered vehicle is registered, and the backend returns **HTTP 428** from `/manual/ask`, `/maintenance/evaluate`, `/troubleshooting/ask` until then.

---
## 1. One-time setup (Windows PowerShell)
```powershell
cd brake_poc
python -m venv .venv
.\.venv\Scripts\Activate.ps1                 # if blocked:  Set-ExecutionPolicy -Scope Process Bypass
pip install -r requirements.txt              # large (PyTorch). For a quick offline run see README "Offline / smaller install"
Copy-Item .env.example .env
cd frontend; npm install; Copy-Item .env.example .env; cd ..
# optional local LLM
ollama pull llama3.1:8b
```
The PDF is already at `data\source\aston-martin-manual_brakes.pdf`. **You do not need to run ingestion manually**: the first vehicle registration processes the manual automatically (≈30 s). To pre-process: `python -m backend.cli ingest`.

## 2. Start (two terminals)
```powershell
# Terminal 1 – backend   (Swagger UI: http://127.0.0.1:8000/docs)
.\.venv\Scripts\Activate.ps1
uvicorn backend.main:app --reload

# Terminal 2 – frontend  (http://localhost:5173)
cd frontend
npm run dev
```
Start from a clean state any time (Terminal 3, backend stopped): `Remove-Item data\brake_poc.db, data\processed\*, data\indexes\*, data\extracted\* -Recurse -Force -ErrorAction SilentlyContinue`

## 3. Automated checks (run before the demo)
```powershell
pytest backend/tests -q                 # expect: 91 passed (≈1–2 min; ingests the real PDF)
python -m backend.cli eval              # expect: passed 39 / 39, failed 0
cd frontend; npm run build; cd ..       # expect: "built in …s", no TypeScript errors
```

## 4. API-level proof of the vehicle-first gate (backend running, nothing registered yet)
```powershell
$b = "http://127.0.0.1:8000/api"
Invoke-RestMethod "$b/vehicle/context"                       # registered : False
foreach ($p in "manual/ask","maintenance/evaluate","troubleshooting/ask") {
  try { Invoke-RestMethod -Method Post "$b/$p" -ContentType application/json -Body '{"question":"minimum front disc thickness","symptoms":"noise"}' }
  catch { "$p -> HTTP " + $_.Exception.Response.StatusCode.value__ }     # expect 428 for all three
}
# a vehicle the manual does NOT cover is rejected:
(Invoke-RestMethod -Method Post "$b/vehicle/register" -ContentType application/json -Body '{"manufacturer":"Ford","model":"Focus","manufacturing_year":2015,"mileage_km":50000}').context.dashboard_enabled   # False
```

## 5. UI walkthrough (what you should see)
| # | Action | Expected result |
|---|---|---|
| 1 | Open http://localhost:5173 | **Only** “Step 1 · Register your vehicle”. No tabs, no chat. |
| 2 | Try a non-covered vehicle: Ford / Focus / 2015 / 50000 → *Register* | Step 2 screen: ✗ “NOT covered by the uploaded workshop manual”; no dashboard button; “Change vehicle details”. |
| 3 | Register: **Aston Martin · V8 Vantage · Coupe · 2012 · 45000 km** (leave history empty) → *Register vehicle & initialise context* | Spinner (first run processes the manual, ≈30 s), then **Step 2 · Vehicle context** |
| 4 | Read the Step 2 screen | ✓ covered (variant/year *not verifiable* warning) · **28 applicable specifications** with printed + PDF pages (e.g. Front disc min thickness **30 mm, p.6-3-2, PDF 2**) · **8 rules established, 4 not established** · warnings: mixed manual versions, **no maintenance schedule in the manual**, unit anomalies |
| 5 | *Open vehicle dashboard →* | Dashboard with exactly 5 tabs; header shows “2012 Aston Martin V8 Vantage Coupe · 45,000 km” and “✓ Covered by uploaded manual” |
| 6 | **Ask** → “What brake maintenance is due for my vehicle?” | Violet prompt: *“I can't give a personalised recommendation yet…”* with inputs. **No answer is invented.** |
| 7 | In the prompt enter **Front brake disc thickness 29.5** and **Brake fluid last replaced 2023-12-03** → *Save to my vehicle* | The question is re-asked automatically: **Front brake disc: URGENT – professional inspection – measured 29.5 mm is below the manufacturer minimum of 30 mm**, cited p.6-3-2 / PDF 2 / section 06.03; other items “Insufficient information”. |
| 8 | **Maintenance Recommendations** → *Run maintenance assessment* | 1 Urgent, N Insufficient information (+ any Not due). Brake-fluid row = **Insufficient information** (manual has no interval) – *not* “Due”. |
| 9 | **Edit vehicle** (header) → add pad 3.0 mm, rear pad 4.1, handbrake clicks 4 → Save | Context re-initialised; maintenance now shows those items **Not due** with citations |

## 6. Sample questions (Ask tab) and what must happen
Demo vehicle after step 9: 2012 V8 Vantage, fluid replaced 2023-12-03, front disc 29.5 mm, front pad 3.0 mm, rear pad 4.1 mm, handbrake 4 clicks. No question needs the vehicle to be re-entered.

| Question | Expected |
|---|---|
| What is the minimum front brake disc thickness? | **30 mm** (p.6-3-2, PDF 2, §06.03) + “Applied to your vehicle”: **URGENT** (29.5 < 30) |
| What is the rear brake disc specification? | Rear specification table: initial **28.0 mm**, minimum **26.0 mm**, runout <70 (p.6-4-1, PDF 7). Rear runout unit is printed `mm` (flagged) |
| When should my brake fluid be replaced? | “**The uploaded manual does not establish this**” + vehicle block: last replaced 2023-12-03, *cannot be classed as due or overdue*; cites the hygroscopic warning. If the date is missing it asks for it |
| What brake fluid does my car use? | **Castrol Response Super DOT 4, not silicon based** (p.6-3-2 / 6-4-1) |
| What is the minimum brake pad lining thickness? | Front **2.5 mm**, rear **2.5** (no unit printed), handbrake **2 mm**; vehicle: front pad 3 mm → **Not due** |
| Is my front brake pad lining OK? | Front limit 2.5 mm; vehicle: **Not due** (margin 0.50) |
| How many clicks should the handbrake be adjusted to? | **4 clicks** (p.6-5-3); vehicle: 4 clicks matches |
| What is the torque for the front caliper bolts? | **20 Nm + 66–70°** (p.6-3-2) |
| What could cause rear brake squealing? | “**If the handbrake pads are binding, a squeal will be emitted from the rear brakes**” (p.6-5-4, PDF 14) – no other cause invented |
| Why is there a grinding noise when I brake? | “The manual does not state a cause…” + safety note; no invented diagnosis |
| How often should brake discs be replaced? | “**Not established**” – disc replacement is condition-based (30 mm front / 26 mm rear) |
| What is the recommended tyre replacement age? | Out of scope: “does not contain enough information” – never presented as an Aston Martin rule |
| What brake maintenance is due for my vehicle? | Personalised rule-engine answer (badge “rule engine”), cited |

## 7. Troubleshooting tab (symptom → expected)
| Symptom | Expected |
|---|---|
| Squeaking noise from the rear brakes | Possible cause: binding handbrake pads (**p.6-5-4**); vehicle checks (rear pads, handbrake cable) |
| Grinding noise during braking | *No manual-stated cause*; related pad/disc limits as references; “Your vehicle's data vs limits”; safety warning |
| Brake warning light is on | Manual statements: handbrake lamp lit when applied (6-5-1), low brake fluid lamp/message (6-6-1), ABS/DSC lamps (6-9-1/6-9-2); **no fault-finding procedure invented**; safety warning |
| Unusual brake pedal feel / Vehicle pulling to one side | **No stated cause**; loosely related manual statements shown *only* as “references, not stated causes”; safety warning |
| Brake vibration when slowing down | No stated cause; runout (<70 μm) and min-thickness limits as references; vehicle check shows front disc URGENT |

## 8. Source Explorer & System Status
* **Source Explorer** → search “handbrake clicks” → top result printed p.6-5-3 / PDF 13; *Load tables* with PDF page `2` → front specification tables with values and units; filter by sub-system / content type.
* **System Status** → counts (39 pages, 40 tables, 535 chunks, 28 specs), FAISS + FTS5 status, embeddings in use (shows **tfidf fallback** if Sentence-Transformers isn't installed), LLM health, *Run evaluation suite* (39/39), extraction report warnings.


