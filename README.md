# Brabant in Beeld

A Dutch Streamlit dashboard and local tool-calling assistant for population development in Noord-Brabant. This is a small technical interview project scoped to roughly four hours. The assignment asks for three insights from public CBS figures and an agent that retrieves statistics autonomously before responding.

Noord-Brabant combines large cities with smaller municipalities and several recent reorganizations. January population counts have an explicit reference date, a clear unit and an independent provincial total. That makes it possible to demonstrate both growth and the limits of historical comparisons.

## Run on Windows

Double-click **Start Brabant in Beeld.cmd** in the extracted project folder. Install Python 3.11 first. The launcher creates a local virtual environment if needed, installs missing dependencies and opens the dashboard in your browser. Keep the terminal open while using the app. Press Ctrl+C to stop it.

For chat, install Ollama and run `ollama pull qwen3:4b` once. The launcher tries to start the Ollama desktop app from its default Windows location if the service is offline. The dashboard works independently of Ollama.

### Manual setup

Use Python 3.11, Git and a running local installation of Ollama. From the project folder in Command Prompt:

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
ollama pull qwen3:4b
python -m streamlit run app.py
```

For an existing environment, activate it and skip creation. In PowerShell, activate with `.\.venv\Scripts\Activate.ps1`. If the model already appears in `ollama list`, the download step is optional. Start the Ollama desktop app or run `ollama serve` in another terminal if the local service is stopped. Open the local URL printed by Streamlit.

The dashboard needs internet access to CBS on a cache miss. Chat uses the Ollama Python SDK on 127.0.0.1:11434. No API key is required. To use another installed model with thinking and native tool support, set `OLLAMA_MODEL` before launch. The default is `qwen3:4b`.

## Explore the dashboard

- **Trend** shows the population on 1 January of the selected end year, absolute change and percentage change since the start year. Select the province or one municipality. The default view ends at the latest available provincial observation in the supported window.
- **Growth** ranks comparable municipalities by percentage change. Switch between the extremes and the full ranking. Negative bars indicate decline. Expand the exclusions to inspect missing data and reorganizations.
- **Distribution** uses treemap area to show municipal population in the end year. Hover for exact counts. The three largest available municipalities appear above the chart.

Chat dates are independent of dashboard controls. The default comparison uses 2022 through the latest year. A lookup without dates returns the latest year.

## Architecture

```mermaid
flowchart TD
    CBS[StatLine 70072ned] --> D[Requests and Pandas]
    MAP[Regional classification 86247NED] --> D
    D --> C[Streamlit cache]
    C --> T[Python population tools]
    C --> UI[Dashboard and Plotly]
    T --> UI
    Q[Chat and recent conversation] --> A[Bounded agent loop]
    A <-->|Native calls and Dutch responses| L[Local Ollama Qwen3 4B]
    A -->|Validated arguments| T
    T -->|Structured result| A
    A --> R[Grounding checks and expandable trace]
```

Requests projects only the required fields, batches geographic filters and follows OData pagination. The cached Pandas frame provides a common year and region index for both interfaces. Streamlit caches successful loads for 24 hours within the running server. Plotly provides hover details and responsive charts. Pytest uses synthetic fixtures and mocked chat responses.

## Ask the assistant

- Hoeveel inwoners heeft Eindhoven?
- Hoeveel inwoners heeft Valkenswaard per jaartal vanaf 2015?
- En in 2020?
- Hoe is de bevolking van Helmond veranderd sinds 2015?
- Vergelijk Eindhoven en Tilburg.
- Welke Brabantse gemeente is het snelst gegroeid?
- Welke gemeenten hebben te maken met bevolkingskrimp?
- Hoeveel inwoners heeft Noord-Brabant?

`get_population(region, start_year, end_year)` resolves one current municipality or the province. Equal dates give one observation. A start alone means through the latest year. An end alone selects that year.

`compare_population(regions, start_year, end_year)` accepts distinct municipality names or `["all"]`. It returns ranked rows, decline flags, excluded places and reasons. Equal years rank by size. Growth is the end count minus the start count, divided by the start count for the percentage and multiplied by 100. A zero baseline yields an undefined percentage. Ranking uses unrounded values.

Every chat turn goes to the local model, including annual series, rankings, corrections and follow-ups. The model chooses native tools and arguments, reads structured results or validation errors, and writes the Dutch answer. It can ask for clarification or decline a request. The last six messages provide conversational context. Start a new conversation to clear context.

Python validates tool names, argument signatures, years and places. It calculates all statistics. Before displaying an answer it checks numerical claims against the data sent to the model and checks requested years against the periods retrieved. A failed check gives the model another opportunity within a budget of five model turns and five tool calls. The app shows a technical message if verification fails. These checks cannot guarantee correct interpretation or that every supported number is attributed to the right municipality.

The expandable trace shows the actual native calls and complete results. For large rankings the model receives the first and last five rows, extremes by change in residents, total row count and exclusions. Annual results include each January observation, gaps and a warning where boundaries changed.

## Data and comparability

- [Regionale kerncijfers Nederland, 70072ned](https://opendata.cbs.nl/statline/#/CBS/nl/dataset/70072ned/table) supplies every population figure. [DataProperties](https://opendata.cbs.nl/ODataApi/OData/70072ned/DataProperties) defines `TotaleBevolking_1` as registered population on 1 January. Observation keys are `RegioS` and `Perioden` (YYYYJJ00).
- [Gebieden in Nederland 2026, 86247NED](https://opendata.cbs.nl/ODataApi/OData/86247NED/DataProperties) links municipal codes to province code `PV30` in `Code_28`. Codes have trailing spaces. The app trims them and checks for 56 distinct municipalities. It uses the official province observation separately. It checks complete municipal sums against the province.
- The [table notes](https://opendata.cbs.nl/ODataApi/OData/70072ned/TableInfos) and [period notes](https://opendata.cbs.nl/ODataApi/OData/70072ned/Perioden) reviewed on 31 December 2026 indicate final January population counts through 2026. Other indicators have provisional entries. Recheck these notes when advancing the end year.
- The app supports 2015–2026 for a decade of history including the assignment's 2015 example. All current municipalities have observations from 2022. Earlier years have gaps for newly formed municipalities. Nulls remain missing. Former municipalities are outside the current list. Historical distributions can therefore cover only part of the province.
- [Regional descriptions](https://opendata.cbs.nl/ODataApi/OData/70072ned/RegioS) identify reorganizations even where codes persist, for example Tilburg in 2021. Comparisons spanning a recorded reorganization or missing observation are excluded. Single-year observations remain available. Minor boundary corrections may still affect trends. Population change includes all causes.

## Verification

Run the offline suite from the repository root with the environment activated.

```cmd
python -m pytest -q
```

For a live check, launch the app and confirm the three plots appear. Change the start year to 2015 and inspect the exclusions. Open the assistant, try an individual lookup and a ranking, and expand the trace to check the native calls, returned values, dates and source. Try Amsterdam, a future year and a housing price question to check refusals.

## Limitations and next steps

- Qwen3 4B can spend its token budget reasoning, select an unintended region or misread a follow-up. Responses can take minutes on local hardware. Inspect the trace for interpretation errors. A failed call or exhausted budget can produce a clarification instead of an answer. Evaluate a larger local tool-capable model such as Qwen3 8B against a fixed Dutch question set before switching.
- The 2026 classification is pinned. Refresh the geography table, membership check, period metadata and boundary review together for the next release. Historical boundary harmonization would allow more valid long-term comparisons.
- A cold start needs CBS. A persistent last-known-good snapshot with a visible retrieval date would improve resilience. Additional time could also support automated live evaluation of model routing and a table export for research.
