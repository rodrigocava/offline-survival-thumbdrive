SÃO PAULO OFFLINE – EMERGENCY DRIVE
====================================

Everything here works without internet. Double-click the launchers; Java and the readers
for Mac (Intel and Apple Silicon), Windows and Linux are on the drive.


maps/
  sao-paulo-A0.pdf            Whole city on one A0 sheet (~1:68 000). Vector PDF: zoom in as far as
                              you like. Every street is named (tiny on paper, sharp when zoomed) and
                              the names are searchable with Ctrl+F / Cmd+F. 2 km reference grid.
                              Hospitals (H) and UPA/AMA/pronto-socorro (+) are marked in red.
  sao-paulo-centro-A1.pdf     Centro expandido (Pinheiros – Mooca, Santana – Ibirapuera) on A1, ~1:29 000.
  servicos-de-emergencia.pdf  Directory: hospitals, UPA/AMA, UBS, pharmacies (24h flagged), fire
                              stations, police, Defesa Civil, shelters, drinking water – with address,
                              bairro, phone, grid square on the A0 map (and the A1 map in brackets)
                              and coordinates to paste into the route planner. In Portuguese.

  Make a map of any other area or paper size (needs Python with: pip install osmium matplotlib numpy):
    python render_map.py region.osm.pbf mymap.pdf --bbox=-46.70,-23.60,-46.62,-23.54 --paper A3 --title "Vila Madalena"
  (bbox = minimum longitude, minimum latitude, maximum longitude, maximum latitude; get them from
   openstreetmap.org → Export)


routing/   Offline route planner (GraphHopper) – car, bike and on foot, with turn-by-turn directions
  Start it by double-clicking:
    Mac:      "Start (Mac).command"   (first time: right-click → Open, if macOS asks)
    Windows:  start-windows.bat
    Linux:    start-mac-linux.sh
  Your browser opens http://localhost:8989 once it's ready (10–60 s, slower from a USB 2 stick).

  Using it offline:
    • The normal background map needs internet. Offline, open the layers button (top right of the map)
      and tick "Routing Graph": the roads are then drawn from the offline data (zoom in to see them).
    • Address search needs internet. Offline, set start and destination by right-clicking the map,
      or type coordinates like  -23.5614,-46.6559  into the boxes (the services directory lists them).
    • Choose car / bike / foot at the top. The turn-by-turn list is under the route summary.
      You can export the route as GPX for a phone or GPS.
    • Stop it by closing the terminal window.

  This plans routes and gives turn instructions; it doesn't follow your position live. For
  live GPS navigation without signal, use Organic Maps on your phone (apps/OrganicMaps-Android)
  with the São Paulo map downloaded in the app beforehand.

  Coverage: Greater São Paulo, ABC, Guarulhos, Jundiaí, Mogi das Cruzes and the coast to Santos/Guarujá.


library/   Offline books and encyclopedias (Kiwix)
  Start it by double-clicking:
    Mac:      library/"Start library (Mac).command"
    Windows:  library/start-library-windows.bat
    Linux:    library/start-library-mac-linux.sh
  Your browser opens http://localhost:8090 with every book on the shelf and a search box that
  searches all of them. Contents depend on the profile chosen (see tools/setup-library.sh):
  disaster/medicine/water/food/knots manuals, WikiMed, Wikipedia (PT, EN summaries), iFixit,
  Wikivoyage… On Android: install library/readers/kiwix-*.apk and open the .zim files with it.
  Route planner and library can run at the same time.


ai/   Offline AI assistant (optional, added with: tools/setup-library.sh DRIVE --with-assistant)
  Start it by double-clicking "Start assistant (Mac).command" on the drive (or ai/start-assistant-windows.bat,
  ai/start-assistant-mac-linux.sh). It also starts the library and the route planner, opens
  http://localhost:8765, and stops everything when you close its window.
  • Quick buttons: nearest hospital / UPA / 24h pharmacy, walking route, first aid, safe water,
    power outage, flood, search the library, "what's on this drive?". Or type any question (PT or EN).
  • It uses tools instead of guessing: finds services near a bairro/street/station (from the
    services directory data, maps/services.json), plans routes with the route planner, and searches
    and reads the library books – each step shows up as a small box you can open, with links.
  • ⚙ Settings: language, your usual location ("near me"), Small model (~4B, fast, any laptop) or
    Medium (~9B, better, needs ~16 GB RAM), "think harder". Saved only in that browser.
  • The AI can be wrong. It is told to put emergency numbers first and to base medical answers on the
    library – still check doses and addresses. Logs are in ai/logs if something doesn't start.
  • Models: the newest Qwen GGUF builds (Q4_K_M) chosen at each update. Pin a specific one in ai/models.conf.
  • Engine: llama.cpp for Mac (Apple Silicon uses the GPU), Windows and Linux; Java from routing/jre.


apps/
  KeePassXC/            Password manager. Windows: unzip the Win64 .zip and run KeePassXC.exe (portable).
                        Mac: open the .dmg (arm64 = Apple Silicon) and run it from there or drag to
                        Applications. Linux: the .AppImage (chmod +x, then run).
                        Keep your .kdbx database on the drive; it is encrypted with your master password.
  OrganicMaps-Android/  Offline maps + live GPS navigation app for Android (install the .apk).


tools/
  ga2keepass.py         Moves your Google Authenticator 2FA codes into KeePassXC (see below).
  setup-*.sh, *.py      The scripts that built this drive. update-*.sh run them in update mode.


UPDATING (about every 6 months)
  Mac:    double-click "Update everything (Mac).command" on the drive.
  Linux:  sh tools/update-all.sh
  Updates maps + services directory + route planner, then library + readers + apps + AI engine and
  models (switching to newer Qwen models when they come out). Needs internet. Only downloads what
  changed. Close the assistant / route planner / library first. If a step fails, what's on the drive
  keeps working – the summary at the end says which step had a problem.
  Just one part: "Update maps (Mac).command" or "Update library (Mac).command", or
    tools/update-maps.sh --no-pdf       routing only        --no-routing   PDFs only
    tools/update-library.sh --profile essential|standard|full     change what the library holds
    tools/update-library.sh --models small                        keep only the small AI model
    tools/setup-library.sh /Volumes/DRIVE --list                  see sizes before downloading
  Updating the scripts themselves: put  SCRIPTS_URL=<zip url>  in tools/self-update.conf (for example
  a GitHub repo's "archive/refs/heads/main.zip"); "Update everything" then fetches the newest scripts first.
  Map downloads are cached in ~/.cache/sp-offline on the computer you update from (~2 GB, safe to
  delete). Needs osmium-tool on that computer (brew install osmium-tool) for the São Paulo cutout.


GOOGLE AUTHENTICATOR → KEEPASSXC
  1. On the phone: Google Authenticator → ⋮ → Transfer accounts → Export accounts → select all.
     The app blocks screenshots, so photograph each QR code with another phone or the laptop camera
     (or scan them and copy the otpauth-migration:// text). There may be several QR codes.
  2. On the computer (offline is fine):
       pip install opencv-python-headless
       python3 tools/ga2keepass.py photo1.jpg photo2.jpg -o ~/2fa.csv --show-codes
     Compare the printed codes with the phone.
  3. KeePassXC → Database → Import → CSV File… → pick ~/2fa.csv → check the TOTP column is mapped →
     save the new database on the drive (or merge it into yours: Database → Merge From Database).
  4. Delete the CSV and the photos (they contain your 2FA secrets). Keep the phone setup as it is;
     KeePassXC is the backup.

Map data © OpenStreetMap contributors, available under the Open Database License (openstreetmap.org/copyright).
Library content © its respective authors (Wikipedia CC BY-SA, etc.), distributed by Kiwix.
AI models: Qwen (Apache 2.0) via Hugging Face; engine: llama.cpp (MIT).
