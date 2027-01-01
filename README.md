# Siper_5bot

Size and optimise hybrid renewable energy systems through Telegram.

## Vercel mode

The cloud entry point is api/index.py. Stop local polling before switching. Use a private Vercel Blob store connected to production and add TELEGRAM_BOT_TOKEN as a sensitive production variable. The project uses the official Vercel Blob SDK with automatic store credentials. Never upload .env or .env.local. Cloud projects are separate from local projects.

Run `vercel deploy --prod` from this directory. Verify the production alias in the Vercel dashboard and run `python webhook.py https://YOUR-PRODUCTION-ALIAS.vercel.app` only with your own verified domain. This sets a secret header and one Telegram connection. Test /start and /review. To return to local mode, run `python webhook.py --disable` first.

Reports run as Starlette background tasks with a 300-second function limit including NASA downloads. Large searches may time out without a retry. Avoid concurrent generation for the same chat. Use smaller search ranges or local mode for long jobs. Blob storage and compute can incur usage charges. Do not expose the project to unrestricted use without quotas.

A private-chat Telegram bot for preliminary hybrid system feasibility in NGN. Uses Python polling. Keep the process and internet connection running. This independent screening model does not reproduce or validate against HOMER Pro.

## Run on Windows

Open `.env` beside `bot.py` in Notepad. If missing, copy `.env.example` to `.env`. Paste your BotFather token immediately after `TELEGRAM_BOT_TOKEN=`, save and restart the bot. A token already set in the environment takes priority. Keep the real token out of the example file.

In this prepared workspace, open PowerShell in the project folder and run `.\start.ps1`. The launcher prompts privately for the token if TELEGRAM_BOT_TOKEN is unset. Use the token for @siper_5bot from Telegram's @BotFather. Register that username there first if available and needed. Never send a token to this chat or commit it.

For a fresh installation with Python 3.11 or later, run the following in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\start.ps1
```

If PowerShell scripting is disabled, set TELEGRAM_BOT_TOKEN in the process environment and run `.\.venv\Scripts\python.exe bot.py`. On Linux use .venv/bin/python. One polling process per token. The prepared workspace uses .localdeps for openpyxl if no virtual environment is present.

One editable project per private chat is stored as unencrypted JSON and JPEGs under projects/<chat ID>. Restrict host access. Anyone able to message the bot privately can run jobs. Deploy behind an access policy before public use. Stop the process before deleting project folders. Telegram handles messages and files. NASA receives coordinates and year only when selected.

## Enter a project

1. Open the bot and send /start. Enter one section per message. Use /edit to replace a section, /review to inspect entries and /start to resume. Changing the site clears uploaded time series. Previously entered components are retained when deselected and restored when selected again. Review before generating.
2. Supply place, latitude, longitude and completed year separated by vertical bars. Use local solar time for schedules and uploads. The [NASA POWER hourly API](https://power.larc.nasa.gov/docs/services/api/temporal/hourly/) uses LST here. Align civil clock measurements to that basis before combining data.
3. Each appliance line gives name | watts | quantity | start hour | duration hours. Repeat lines for multiple intervals. Schedules repeat daily and wrap midnight. Alternatively enter csv. Select source names separated by spaces. For a first solar study choose pv.
4. Choose nasa or csv for weather when prompted. /template creates the full year with blank values. Upload UTF-8 comma-separated documents under 5 MB with timestamp first and any subset of solar_W_m2, wind_m_s, temperature_C, load_kW. Delete unused columns. Uploading replaces matching columns. Use hourly means for each interval beginning YYYY-MM-DD HH:00, Jan 1 through Dec 31 inclusive, in order. No gaps, duplicates, NaN or blank cells. PV needs GHI and temperature. Wind needs wind speed. The included 2025 template has 8,760 rows. Leap years require 8,784.
5. Enter one model per line per library section. Use decimal points and no thousands separators. The common fields are model | unit rating | counts | capital | replacement | annual maintenance | lifetime years | efficiency percent. Prices are per unit in NGN. Rating is kW except usable battery kWh. Use integer counts like 0,1,2,4. Each design selects one model per type at one count. Use count 0 to allow omission or off to disable storage. Include zero for both inverter and controller to search AC-only alternatives alongside PV or wind. Positive DC generation requires a controller and inverter.
6. Follow prompts for extra fields. PV rating is nameplate DC and efficiency accounts for remaining losses after temperature. Turbine curves use speed:power pairs in m/s and kW, comma separated. Include cut-out in the curve. Battery efficiency is round-trip. Enter actual feedstock mass per day, gas yield and heating value for biogas. Enter fuel or grid prices and operational emissions factors. No prices are assumed.
7. Enter economics, annual energy constraints and sensitivity multipliers. The explicitly chosen default sensitivity set changes one factor at a time. Custom rows can combine changes. Limit the Cartesian product including sensitivity cases to 10,000 trials. Send photos with component type captions using /pictures. Use images you have rights to. One photo represents a component type across models. Schematic drawings fill gaps.
8. Press Generate. Jobs are serialized. Excel includes all trials with feasibility flags, hourly base winner data, inputs and discounted costs. PDF compares up to five feasible base designs. If none passes, inspect rejected designs in Excel. No winner is assumed.

## Interpretation

The methods pages give formulas and units. Simulation prioritizes PV and wind via a shared DC controller and inverter, then battery, daily biogas, grid and diesel. Grid is continuously available up to selected rating. No grid export, generator charging, dispatch price optimisation, seasonal fuel carryover, degradation, surge check or dynamic battery aging. Wind is used at input height. PV uses horizontal irradiance. The battery starts empty each representative year. All biogas output counts as renewable. Grid electricity receives no renewable credit. Excess is curtailed DC energy. Check design compatibility separately.

Annual demand and resources repeat over project life. Costs are constant in real NGN. Equipment replacements occur at lifetime multiples before the end of the project. The lowest NPC among feasible searched combinations wins under this dispatch policy. Results are preliminary estimates only.

All values in test_project.py and the preview files are synthetic arithmetic fixtures. They are never used as bot defaults.
