---
name: california-skies     # becomes the repo name: 3-40 chars, [a-z0-9-]
visibility: public         # public (private needs the org on Team — see PLAN.md)
cloud: none                # none | aws
monthly_cap_usd: 0         # 0 when cloud: none; never above the account cap
merge: auto                # auto (cloud: none only) | manual — who merges pull requests
summary: Fly a small plane over real California terrain, find places worth visiting and save them for a trip
---

## Problem
I want to discover places in California to visit, hike and eat, but the tools for it are
lists and review sites, and browsing them feels like work. Flight simulators make
exploring fun, but the good ones are huge paid installs, and when you fly over somewhere
beautiful they don't tell you what it is or help you go there. I want a game I can open
from a link, on a laptop or a phone, that is a joy to fly, looks beautiful, and leaves me
with a list of real places I now want to see.

## Smallest useful version
One web page on GitHub Pages. Fly a small plane over the **San Francisco Bay Area and
Marin**, built from real elevation data, and discover 20 real places. More of California
comes after the flying is fun (see *Build order*).

**The feel comes first.** Flying is assisted and forgiving by default, not a cockpit
simulation.
- **Controls:**
  - keyboard: arrows or WASD to steer, Shift/Ctrl for throttle, Space to boost;
  - phone: a thumb stick on the left, throttle and boost on the right.
  - Let go and the plane levels itself. Invert-pitch is a setting.
- **Physics:** simple and smooth. The plane banks into turns, gains speed in a dive, loses
  it in a climb, and recovers by itself from a stall. Ridge lift pushes it up windward
  slopes.
- **Camera:** a chase camera that lags slightly, leans with the bank and widens with speed.
- **Time to fun:** one tap starts you already airborne, heading for the Golden Gate at
  golden hour. No menu maze, no takeoff required.
- **Pace:** distances are real but the plane is arcade-fast, so the next place is never
  more than about 60 seconds away. Tune speed to that number.
- **Crashing is cheap:** a splash or a puff, then back in the air within 2 seconds, a
  little way back. No lives and no game over while exploring.

**Scenery: stylized, not photographic.** A warm illustrated look, drawn by the game, that
runs on a phone. It should look like a travel poster you can fly through.
- Real hills and coastline, colored by height, slope and distance from the sea: golden
  grass, dark forest, pale cliffs, beaches, blue water with sun glints.
- Instanced trees and simple city blocks where they belong; hand-modeled, low-poly
  Golden Gate Bridge, Bay Bridge, Alcatraz and a San Francisco skyline.
- Atmospheric haze, soft clouds, and the thing that makes it San Francisco: a low fog bank
  that pours over the Marin headlands.
- Time of day: golden hour by default, plus day, sunset and night with city lights.

**Obstacles and things to do.**
- **Obstacles:** terrain, bridge towers, buildings, hot-air balloons, flocks of birds that
  scatter, and turbulent storm cells. Each can be seen at least 3 seconds ahead at cruise
  speed, and a near miss scores points.
- **Three short challenges,** each 1–2 minutes, retry in one tap, best time kept:
  *Under the Gate* (rings beneath and around the bridge), *Fog Runner* (race the fog bank
  along the ridge) and *Coast Run* (low along the cliffs).
- **Free flight** is the default and never nags.

**Discovery: the reason it exists.**
- Places show as soft beacons of light, one color each for **see, hike, eat** and **stay a
  while** (beaches, towns, parks). Fly near one and a small card slides in without pausing
  or covering the view: name, one line on why it's worth going, and a **Save** button.
- Opening the card pauses the game: a short description, best season, rough time needed,
  hike length where it applies, and links to the official page and to directions.
- **My trip:** everything saved, grouped by area, with notes and a "been there" tick.
  *Open in maps* links each place, and *Copy list* exports it as text. A share code moves
  the list to another device.
- **Passport:** a map that fills in as you discover places, so there is always a next one.
- Saves live in the browser's storage on the device. No account, and nothing is sent
  anywhere.

**Place data must be true.** It is a reviewed file in the repo, `data/places.json`, not
generated at play time.
- Every place has an id from OpenStreetMap or Wikidata, coordinates, a source URL, and the
  date it was checked. A place without a source does not go in. Never invent a place, a
  trail length or an opening time.
- **Food goes stale fastest,** so list food *areas* and long-standing institutions (for
  example the Ferry Building, or oysters at Tomales Bay), never ratings, prices or hours.
  The card says "check it's open" and links to a live map search for the name.
- Hikes link to the park's own page for closures and permits.

**How it's built.**
- **Static files only,** in `site/`, published by the template's `pages.yml`. **No new
  workflow is needed;** if you think one is, stop and say why in the issue.
- **Three.js**, one pinned version, copied into `site/vendor/` with its license. Plain
  JavaScript modules, no framework, no build step, no CDN, no runtime network requests
  except the links a player taps.
- **Terrain is baked, not streamed.** `tools/bake_terrain.py` downloads open elevation
  tiles (AWS Terrain Tiles, "terrarium" PNGs, height = R×256 + G + B/256 − 32768 meters,
  no key), cuts them to the region, and writes compact 16-bit height tiles into
  `site/terrain/`, committed to the repo. The game never depends on someone else's server.
- **Level of detail:** tiles near the plane are fine, far ones coarse, with skirts to hide
  the seams. Height queries for collision use the same data as the mesh.
- **Code split for small PRs:** `flight.js` (pure physics, no drawing), `terrain.js`,
  `world.js`, `places.js`, `trip.js`, `input.js`, `ui.js`, `main.js`. The physics, trip and
  place-matching code runs in Node without a browser.
- **Original everything:** the plane, name, art and sounds are this project's own. No real
  aircraft makers, airlines or other games' look, names or levels. Sounds are made with
  WebAudio: engine, wind, a chime on discovery; a mute button, remembered.
- **Credits page:** the elevation sources, "© OpenStreetMap contributors" (ODbL), Wikidata,
  and three.js. A line says it is a game, not for real navigation.

**Build order.** One agent run is limited to 30 minutes and 60 turns, so each step is its
own PR and leaves the site playable. **The first build issue covers step 1 only.** End its
PR by listing what step 2 needs. The owner starts each later step with its own issue.
1. **It flies.** `bake_terrain.py` and the Bay Area terrain, water, sky and haze; the
   plane, assisted flight, chase camera, keyboard and touch; crash and respawn; tests. If
   the elevation tiles can't be fetched from the runner, say so and stop.
2. **It's beautiful.** Coloring, trees, bridges, skyline, fog, clouds, time of day, sound.
3. **It's worth exploring.** 20 places, beacons, cards, save, My trip, passport.
4. **It's a game.** Obstacles, near misses, the three challenges, best times.
5. **More of California,** one region per PR, each with at least 15 places, loaded only
   when you choose it: Big Sur and Monterey, Yosemite and the High Sierra, Lake Tahoe,
   Los Angeles and Malibu, Death Valley, the Redwood Coast, San Diego.

Not in v1: multiplayer, accounts, real weather or traffic, satellite photos, VR, realistic
cockpit instruments, restaurant ratings or bookings, AI-written place text at play time,
or anything that needs an API key.

## How we'll know it works
- **Flight, in Node (fast, deterministic):** the same inputs always give the same path.
  - hands off for 10 seconds from a 45° bank ends level, within 3°;
  - a dive gains speed and a climb loses it; a stall recovers without input;
  - speed, height and position stay finite over 10 simulated minutes of random input;
  - flying into a hillside is detected at every speed up to boost, with no tunneling.
- **Terrain:** baked heights are right at known points: Mount Tamalpais and Mount Diablo
  within 60 m of their published elevations, the middle of the Bay within 5 m of sea level.
  Neighboring tiles agree along their shared edge.
- **Places:** a check fails the build if any place lacks an id, source, checked date or
  valid category, lies outside its region, or has coordinates more than 1 km from those
  recorded for its OpenStreetMap or Wikidata id.
- **In the browser (Playwright, in `make test`),** at laptop and phone size:
  - the page starts with one tap, with no console errors and no request to another host;
  - a scripted autopilot flies from the start, passes the Golden Gate Bridge, discovers it,
    saves it, and the save survives a reload;
  - crashing puts the plane back in the air within 2 seconds;
  - every button can be reached by touch, and nothing overlaps at 390 px wide.
- **Performance budget,** checked in the same run: under 250 draw calls and 400,000
  triangles a frame, and under 12 MB downloaded before you're flying. CI has no graphics
  card, so frame rate is **not** judged there; it's judged on my phone.
- **Screenshots in every PR that changes what you see:** the start, the bridge, the hills,
  a place card, and the phone layout. Look at them before opening the PR. Flat, empty or
  broken-looking scenery is a failed PR even when the tests are green.
- **The real test, a human gate after each step:** I play for 10 minutes on my phone. It
  passes if it's smooth, I didn't need instructions, and I wanted to keep going. After
  step 3: I saved at least one place I'd actually go to.

## Cost
GitHub Pages and GitHub Actions on a public repo: $0. Elevation data, OpenStreetMap and
Wikidata are open and need no key. Three.js is free (MIT). No server, database, map
service or paid asset. Building uses my existing Claude plan, one capped run per step.
The baked terrain stays under 15 MB for the first region and 150 MB in total, well inside
Pages' 1 GB limit. Worst-case monthly spend: $0.

## Kill criteria
- **Not fun:** if after step 1 and one tuning PR the flying itself isn't enjoyable, stop.
  No amount of scenery or content fixes that.
- **Too slow:** if it can't hold about 30 frames a second on my phone after one focused
  performance PR, cut the detail; if it then looks bad, stop.
- **Not useful:** if, a month after step 3, I haven't saved or visited a single place
  because of it, keep it as a finished toy and build no more regions.
- **Data trust:** if more than 1 in 20 places turns out wrong or closed, take the food
  category out rather than add a paid data source.
- If any feature needs a key, a server or a paid service, it doesn't go in.
