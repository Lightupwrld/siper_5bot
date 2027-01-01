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

1. Send /start to begin or resume. Answer one question at a time. Use Back within a section and /review for saved answers. Use /edit to replace a section. Cancel edit keeps the previous completed values. Opening /edit abandons the current unfinished section.
2. Type a town and country, then pick a match and confirm the coordinates. Town searches use [Open-Meteo geocoding](https://open-meteo.com/en/docs/geocoding-api) with GeoNames data. Alternatively, use Share location on site or Enter coordinates for a remote site. Pins and manual coordinates skip town lookup. Choose a completed year. Changing the site or year clears uploaded series.
3. Add each appliance and schedule separately. Repeat for different intervals. Start hours use local solar time. Fractional durations are allowed. Choose Finish list when done, or Upload CSV instead of entering appliances.
4. Tap source names to select or deselect them, then Continue. Select NASA POWER or CSV for weather. The [NASA POWER hourly API](https://power.larc.nasa.gov/docs/services/api/temporal/hourly/) receives latitude, longitude and year. Align local clock schedules to local solar time.
5. /template gives the chosen year with blank values. Upload UTF-8 CSV documents under 5 MB with timestamp first and any subset of solar_W_m2, wind_m_s, temperature_C, load_kW. Delete unused columns. Each upload replaces matching columns. Use hourly means for intervals beginning YYYY-MM-DD HH:00, Jan 1 through Dec 31 inclusive. No gaps or missing values. PV needs GHI and temperature. Wind needs speed.
6. Enter per-unit equipment data when prompted. Use decimal points and no currency symbols. Enter search counts such as 0,1,2,4 to test several quantities. Include zero for optional models and both inverter and controller for AC-only alternatives. Choose No battery to skip storage. Enter turbine curve points one at a time, including cut-out. Add another lets you compare models within a type.
7. Enter finances and reliability targets. Choose the labelled default sensitivities or enter custom multipliers one at a time. The maximum is 10,000 trials across all cases. /pictures accepts a photo with a component type caption. Use images you have rights to.
8. Review the entries and press Generate. Excel includes all trials, feasibility flags and hourly winner data. The PDF compares up to five feasible base designs.

## Interpretation

The methods pages give formulas and units. Simulation prioritizes PV and wind via a shared DC controller and inverter, then battery, daily biogas, grid and diesel. Grid is continuously available up to selected rating. No grid export, generator charging, dispatch price optimisation, seasonal fuel carryover, degradation, surge check or dynamic battery aging. Wind is used at input height. PV uses horizontal irradiance. The battery starts empty each representative year. All biogas output counts as renewable. Grid electricity receives no renewable credit. Excess is curtailed DC energy. Check design compatibility separately.

Annual demand and resources repeat over project life. Costs are constant in real NGN. Equipment replacements occur at lifetime multiples before the end of the project. The lowest NPC among feasible searched combinations wins under this dispatch policy. Results are preliminary estimates only.

All values in test_project.py and the preview files are synthetic arithmetic fixtures. They are never used as bot defaults.
