# Presentation Plan - Wroclaw-Focused 7-Slide Pitch

## Core Story

**One-sentence pitch:**  
When floods threaten Wroclaw and Lower Silesia, water authorities need to know which retention corridor deserves feasibility money first; our MVP turns satellite, hydrological, and hackathon data into an auditable shortlist.

**Tone:** local, concrete, human first; technical only after the audience understands why the decision matters.

**Important wording guardrail:** call this a **screening MVP for retention-investment prioritisation**, not an engineering-grade hydrology model, reservoir design tool, or operational flood-warning system.

**Dashboard screenshot paths to use after opening the app:**

- Slide 5 raw point view: open `http://127.0.0.1:8000/risk_dashboard.html#raw` or press **Site data**.
- Slide 6 decision view: open `http://127.0.0.1:8000/risk_dashboard.html` or press **Decision view**.

## Slide 1 - The Problem

**Purpose:** explain the problem in words that make sense even to someone who knows nothing about hydrology.

**Title:** Too much water, too little time

**Visual:** one clean, high-contrast background image or map detail of flood water near homes/streets. Keep it simple. No technical diagram yet.

**On-slide copy:**

> Floods arrive faster than investment decisions.  
> Cities need to know where prevention money helps first.

**Speaker note:**  
"Before engineers design a reservoir, public authorities face a more basic question: out of many possible places, where should we investigate first? If we choose wrong, we waste months, money, and political attention while the next flood season gets closer."

**What to avoid:** do not mention algorithm details, Copernicus, GloFAS, SCS-CN, or ranking yet. The first slide should feel human and obvious.

## Slide 2 - Personal Touch For Wroclaw

**Purpose:** make the audience feel that the problem is local, recent, and remembered.

**Title:** September 2024 was not abstract

**Visual:** 2-3 licensed or team-owned photos of flooded homes, flooded streets, sandbags, or emergency work from Lower Silesia / Wroclaw-region coverage. The strongest layout is a large photo on the left and two smaller stacked photos on the right, with a date strip.

**On-slide copy:**

> 15 September 2024: Wroclaw announced a flood alarm.  
> 18-19 September 2024: the flood wave reached and passed the city.  
> Even if your street stayed dry, somebody in your circle felt this.

**Speaker note:**  
"Everyone in Wroclaw remembers the tension: checking river levels, sandbags, closed spaces, calls to family. And just south-east of us, places around Klodzko, Nysa, Lewin Brzeski, and other towns saw water enter real homes. This is why retention planning is not an abstract map exercise; it decides where the next public money should reduce real fear."

**Photo guidance:** use team photos, municipality photos with permission, or properly licensed press photos. Do not use random scraped images from news sites in the final deck.

**Fact anchors to cite in speaker notes or appendix:**

- Wroclaw city report: flood alarm announced on **15 September 2024**, flood wave reached Wroclaw on **18 September 2024**, and culmination passed on **19 September 2024**.
- NASA Earth Observatory: Storm Boris affected Central Europe from **11-18 September 2024** and water levels near Wroclaw exceeded the highest alert category on **18 September 2024**.

## Slide 3 - The River

**Purpose:** introduce Nysa Klodzka as the concrete geography behind the demo.

**Title:** Nysa Klodzka: one river corridor, many exposed towns

**Visual:** a bare, beautiful photo of the Nysa Klodzka river. No algorithm overlay. No ranking. Ideally use a real river photo near Klodzko, Bardo, Kamieniec Zabkowicki, or Nysa. Add only a thin location caption.

**On-slide copy:**

> A Sudetes river corridor where mountain rainfall can quickly become downstream flood risk.

**Speaker note:**  
"Our hackathon MVP focuses on this corridor because it connects mountain rainfall, existing reservoirs, exposed settlements, and real September 2024 flood evidence. We are not claiming to solve all Wroclaw flood protection in one model. We are showing how a repeatable screening workflow can start with one river basin and scale."

**Optional tiny labels on the photo:** Klodzko, Bardo, Kamieniec Zabkowicki, Nysa.

## Slide 4 - What We Fed Into The System

**Purpose:** show that the system is evidence-based, not a hand-drawn demo.

**Title:** Data in: satellites, gauges, event evidence, hackathon files

**Visual:** four horizontal lanes flowing into a simple "screening model" box.

**On-slide copy:**

> Copernicus ERA5-Land: rainfall by model point  
> CEMS GloFAS: wetness and discharge context  
> IMGW: observed September 2024 peak-flow checks  
> EMSR756 + hackathon files: flood evidence, GIS, source context

**Speaker note:**  
"The MVP combines official Copernicus weather forcing, CEMS/GloFAS hydrological context, IMGW observations, Copernicus EMS flood evidence, and the local hackathon case files. It then runs a simplified river-network risk model. This is still a screening model, but the decision is traceable to real inputs."

**Detail to include only verbally if there is time:**  
"We also use local node coordinates, OSM river display geometry, and rough statistical cost priors, because the buyer question is not only 'where was water?', but 'where should we spend feasibility money first?'"

## Slide 5 - What The System Sees Before It Decides

**Purpose:** show the neutral input/candidate view requested by the user: points on the map with raw available data, no winner and no risk layer.

**Title:** Candidate points before the algorithm chooses

**Visual:** screenshot from the updated dashboard in **Site data** mode:

- Start the app with `python3 main.py --no-browser`.
- Open `http://127.0.0.1:8000/risk_dashboard.html#raw`.
- Capture the top screen: left panel "Candidate points and inputs", map with raw point data panel.

**On-slide copy:**

> First, we show the available evidence at each point: location, rainfall, wetness, GloFAS context, existing retention, and EMS flood evidence.

**Speaker note:**  
"This is the transparent pre-decision view. It does not reveal the best point yet. It simply shows what the model knows about each point in the river network: which places are candidate corridors, where existing reservoirs are, what rainfall came from Copernicus, and where official EMS flood evidence is linked."

**Presenter action:** if doing a live demo, press **Site data** next to **Demo**. Point out that the map deliberately hides ranking, risk colors, and winner badges.

## Slide 6 - The Decision Output

**Purpose:** reveal the algorithmic recommendation and make the result screenshot-ready.

**Title:** Output: where to investigate first

**Visual:** screenshot from the default dashboard decision view:

- Open `http://127.0.0.1:8000/risk_dashboard.html`.
- Capture the first screen with the recommendation panel and map.

**On-slide copy:**

> First corridor to investigate: Kamieniec Zabkowicki  
> 47.6% modelled risk reduction in the downstream corridor  
> 12 protected settlements in the screening model  
> 96.5% top-candidate stability under MVP uncertainty tests

**Speaker note:**  
"For the Storm Boris replay, the model ranks Kamieniec Zabkowicki first. The reason is not just that it is visible on a map: it has the strongest combined screening score across modelled risk reduction, settlements below, rough cost proxy, and decision stability. These are not construction guarantees. They are a defensible shortlist for the next feasibility study."

**Important phrasing:**  
"Best place to investigate first" is safe. "Best place to build a reservoir" is too strong.

## Slide 7 - Product Roadmap

**Purpose:** show how the hackathon MVP becomes a useful service without overstating the current model.

**Title:** From hackathon MVP to planning service

**Visual:** three-stage roadmap from left to right.

**On-slide copy:**

> 1. Better evidence: more events, Sentinel-1 flood extents, terrain and land-cover data  
> 2. Better trust: expert calibration, held-out validation, uncertainty ranges  
> 3. Better product: basin reports, annual monitoring, Case 2 water-quality alerts, Case 3 green-blue infrastructure suitability

**Speaker note:**  
"The product path is clear: more flood events for validation, better satellite flood-extent processing, expert hydrological calibration, and a repeatable evidence report for public water authorities. The same foundation can later expand toward CASSINI Case 2 water-quality monitoring and Case 3 land-cover / green-blue infrastructure suitability. Today we are strongest on disaster-risk and retention prioritisation."

## Closing Line

> We help water authorities move from "where could we build?" to "where should we investigate first, and why?"

## Source Links For The Deck

- CASSINI Space for Water hackathon overview and challenge framing: https://www.cassini.eu/hackathons/
- CASSINI TAIKAI categories: https://taikai.network/en/cassinihackathons/hackathons/space-for-water/categories
- CASSINI TAIKAI FAQ: https://taikai.network/en/cassinihackathons/hackathons/space-for-water/faqs
- Wroclaw city flood timeline report: https://www.wroclaw.pl/dla-mieszkanca/raport-rok-dzialan-wroclawia-po-alarmie-przeciwpowodziowym-wrzesien-2024-2025
- NASA Earth Observatory Storm Boris flood context: https://earthobservatory.nasa.gov/images/153358/rivers-in-europe-burst-their-banks
- Local case files reviewed in this repository: `cases/Case2.pdf`, `cases/Case3.pdf`
