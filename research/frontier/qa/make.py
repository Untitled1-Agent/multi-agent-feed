"""One-time materialization of fictional, authored coordination cases."""
import json
from pathlib import Path
base=Path(__file__).parent
cases=[]
common=[
 "Manage event venue contracts, room bookings and visitor access|events",
 "Monitor fulfillment schedules, handling and delivery capacity|logistics",
 "Review editorial standards, languages, audio and image licensing|content",
 "Coordinate technology service rollouts and maintenance windows|operations",
 "Reserve training rooms and manage facilitator attendance|training",
 "Arrange passenger transfers and accessible transport|travel",
 "Track purchase approvals, prices and supply agreements|finance",
 "Operate packaging lines and manage warehouse inventory|stock",
 "Forecast audience demand and produce marketing campaigns|outreach",
 "Resolve client support tickets and service exceptions|support",
 "Schedule staff rotas, breaks and shift cover|staff",
 "Own exhibition installation and public program calendars|planning"]
def add(project,question,roles,columns,criteria,table,board):
    profiles=[line.split('|') for line in roles.strip().splitlines()+common]
    constraints=[part.split() for part in criteria.split(',')]
    options=[[int(v) if v.isdigit() else v for v in row.split()] for row in table.split(';')]
    messages=[]
    for line in board.strip().splitlines():
        tags,body=line.split('|')
        messages.append({'body':body,'tags':tags.split()})
    assert len(profiles)==16 and len(messages)==12
    cases.append(dict(project=project,question=question,roles=profiles,columns=columns.split('|'),
                      constraints=constraints,options=options,messages=messages))

add("kiln","Which room can host the Friday morning pottery class?",
"""Book rooms for pottery lessons, including glazing spaces and work benches|craft events
Arrange seating for the Friday evening talk on ceramics|events
Approve studio equipment and repair requests|studio
Manage the sculpture display for craft week|craft""",
"workbenches|room free from (hour)|floor finish",">= 12,<= 9,!= carpet",
"17 7 tile;10 8 vinyl;18 10 tile;12 9 carpet",
"""craft|Friday's pottery list now has twelve makers. Each needs a bench of their own.
events|The clay workshop must get into its room by 09:00 for setup.
|For Friday morning ceramics, the landlord won't allow us to work on carpet.
events|Friday evening's ceramics audience needs room for at least 22 stools.
studio|The kiln repair team can enter at 11:00.
craft|Withdraw yesterday's estimate of fifteen benches for the Friday pottery class.
events|The craft talk is moving to a space with a carpet to dampen echoes.
|Saturday clay classes start at 10:00.
stock|Three toolboxes have reached the workshop.
craft|Sculpture setup will use tile protectors in the foyer.
events|Two more students want places on the morning class.
|The new bench cart will be here tomorrow.""")

add("mail","Which courier should collect the annual report envelopes on Monday?",
"""Choose the Monday annual report mailing service and handoff slot|mail delivery
Dispatch this month's corporate stationery order|mail
Print and bind the annual report booklets|print
Schedule express deliveries of shareholder invitations|delivery""",
"envelope limit|pickup hour|price in credits",">= 430,>= 14,<= 90",
"600 17 89;410 16 79;580 12 86;450 15 96",
"""stock|The final report recipient file has 430 addresses, one envelope each. They must go as a single lot.
print|@owner our binder cannot release Monday's annual reports until 14:00.
finance|For this year's report mailing, ninety credits is the absolute ceiling.
mail|Shareholder invites need pickup at 13:00.
mail|Disregard the old 80-credit cap on annual report delivery.
print|Ink for the report cover arrives on Tuesday.
stock|Stationery order is down to 300 envelopes.
delivery|Tuesday's express run now costs 94 credits.
|The April shareholder list has been archived.
finance|Binding the annual report costs 120 credits.
mail|The final mail count may change after the meeting.
print|Extra report copies have been requested for the board.""")

add("orchard","Which truck can take the north orchard pear crop to market tomorrow?",
"""Select freight for the northern orchard's pears, loading and refrigerated transport|fruit logistics
Book vehicles for southern orchard fruit deliveries|fruit
Coordinate pear stall staffing and sales|market
Order reusable harvest crates for the north orchard|stock""",
"crate capacity|loading hour|cooling unit",">= 86,>= 8,!= passive",
"90 11 powered;80 10 powered;96 7 active;110 9 passive",
"""harvest|North block has filled 86 pear crates. Everything has to fit on one vehicle for tomorrow's market.
logistics|Our picking crew up north won't have the pears ready for collection until 08:00.
|For the northern pears the market rejects vans with passive cooling. Any other unit is acceptable.
fruit|South block needs a van with space for 115 crates before lunch.
fruit|The old count of 98 crates for the north pear delivery is obsolete.
market|Pear sales staff should arrive at 07:00 sharp.
stock|North orchard wants another 120 empty bins by Friday.
logistics|Tomorrow's north orchard apple run uses passive cooling.
fruit|The pear tasting at the market needs six people.
|Fresh crate labels have gone to the sorting shed.
fruit|A late quality check may reduce the number of crates.
market|The afternoon market is considering a later opening.""")

add("lantern","Which slot works for tonight's outdoor lantern projection?",
"""Schedule the evening lantern film screening, projector setup and sound|cinema events
Plan daytime screenings in the indoor theater|cinema
Run the evening lantern craft workshop|events
Supervise lighting equipment rental returns|rental""",
"start hour|runtime in minutes|sound system",">= 20,<= 48,!= wireless",
"22 46 wired;19 42 wired;21 52 portable;20 39 wireless",
"""events|The lantern film has to wait for darkness. The earliest we can start outside is 20:00.
cinema|@owner the outdoor crew only have enough battery for a cut lasting at most 48 minutes.
sound|The radio link is down for tonight's open-air projection. Avoid wireless audio.
cinema|Indoor lantern shorts can run up to an hour.
events|Lantern making starts at 19:00 inside the tent.
rental|Wireless microphone returns are due by 20:00 tomorrow.
cinema|Last week's 45-minute limit for the outdoor film has been withdrawn.
|The projection wall has already been painted.
sound|The indoor auditorium is using wireless sound this evening.
events|Food vendors must be off site before midnight.
cinema|A new 42-minute cut may be ready tonight.
|The projector's spare battery has arrived.""")

add("atlas","Which vendor can print the first Spanish city atlas run?",
"""Procure the Spanish street atlas print run and choose its binding and production schedule|maps print
Edit the English city atlas and street index|maps
Manage the tourist map leaflet order|print
Coordinate city atlas launch events|events""",
"run capacity|lead time in days|binding",">= 2400,<= 8,!= glue",
"3100 5 sewn;2300 6 spiral;3000 10 sewn;2600 4 glue",
"""orders|Advance orders for the Spanish street book reached 2,400 copies. We need one printer for the lot.
planning|Only eight days remain for production of the Spanish city atlas.
|The Spanish map book keeps coming apart in testing. Any binding except glue is approved.
maps|English atlas needs at least 2,900 copies.
print|The folding visitor maps must be ready in five days.
events|Launch venue has accepted the Spanish atlas invitation proof.
print|The glue-only rule for the Spanish city atlas was rescinded.
maps|Street names on the English edition have been updated.
stock|An extra pallet of map paper is due today.
finance|Atlas promotion still has 3,000 credits available.
maps|The editor is checking a late change to a road name.
orders|The bookstore may double its request next month.""")

add("bay","Which ferry should take the coastal survey group to East Bay on Tuesday?",
"""Reserve East Bay field team ferry tickets and arrange survey gear transfers|travel survey
Coordinate the West Bay field trip and vessel booking|survey
Reserve East Bay hotel rooms for the survey team|travel
Schedule shoreline sampling at East Bay|field""",
"available seats|boarding hour|equipment allowance in kg",">= 18,>= 7,>= 65",
"22 8 85;16 9 75;26 6 80;19 11 60",
"""survey|Tuesday's East Bay manifest now has eighteen people who have to cross together.
travel|Our bus reaches the eastern pier at 07:00. We cannot board the survey crossing any earlier.
gear|The East Bay team's instruments weigh 65 kg packed. They all need to sail with us.
travel|West Bay boat needs 23 seats for Tuesday morning.
field|East Bay sampling starts at noon on Wednesday.
travel|The East Bay hotel has beds for 20 people.
survey|Ignore the old estimate of 70 kg on Tuesday's East Bay gear list.
|The marine lab expects a parcel on the evening boat.
gear|West Bay survey cases weigh 87 kg.
travel|East Bay return tickets are booked for 16:00 on Friday.
survey|Another scientist is asking to join the crossing.
travel|The team bus is running late.""")

add("caption","Which studio can deliver the French captions for the documentary premiere?",
"""Commission French documentary subtitling and settle caption file delivery|video access
Buy French dubbing services for the documentary|video
Deliver English captions for the premiere|access
Plan the film festival's press interviews|media""",
"minutes of footage covered|turnaround in days|file format",">= 73,<= 5,!= TTML",
"85 2 VTT;70 2 SRT;90 6 SRT;76 3 TTML",
"""video|Our final documentary cut is 73 minutes. The French subtitles must cover the whole film.
planning|The festival needs the French caption track in five days at the latest.
|The premiere player can import any offered French subtitle format except TTML.
video|French voice recording has six days left in the studio.
access|English captions will be in TTML.
media|Press interviews have a separate 90-minute slot.
video|The 80-minute documentary edit is obsolete. Do not use it to quote French captions.
planning|The press screening begins at 18:00.
access|The captions for the short film are already in VTT.
media|A trailer with French text is ready to preview.
access|The festival might delay the subtitle handoff by one day.
video|An editor is preparing extra end credits.""")

add("canopy","Which canopy should cover the spring makers' courtyard stall?",
"""Select outdoor shelter for the spring maker fair, sizing, fabric and hire charges|fair rental
Hire stalls for the indoor winter craft market|fair
Plan the spring courtyard stage and speaker setup|events
Organize the maker fair poster campaign|print""",
"covered area in square metres|daily rental|fabric",">= 24,<= 145,!= mesh",
"25 145 canvas;20 110 vinyl;32 155 canvas;26 139 mesh",
"""fair|We need rain cover over all 24 square metres of the spring courtyard craft stall.
finance|@owner shelter hire for the spring makers is capped at 145 per day.
rental|The courtyard stall cannot use mesh covers this spring. All other fabrics passed.
events|The spring courtyard stage needs 30 square metres.
fair|Winter market booths have a rental limit of 120 per day.
rental|Mesh sidewalls are fine on the speaker platform.
fair|The proposal to limit maker stall cover to 22 square metres was cancelled.
print|Courtyard posters must be ready by Friday.
|The stall lighting order is on its way.
rental|The winter fair rents a vinyl canopy for the entrance.
finance|The sponsor is considering a larger daily allowance.
fair|A second display table might need to go under the cover.""")

add("pack","Which carton can ship the autumn sampler tea set?",
"""Specify outer packaging for seasonal tea gift assortments and shipment materials|packaging tea
Run the monthly loose leaf tea subscription|tea
Choose the printed design for autumn sampler gift cards|print
Schedule the warehouse's gift wrapping shifts|stock""",
"internal width in cm|maximum load in grams|closure",">= 26,>= 940,!= ribbon",
"32 1200 tuck;24 1100 tuck;30 920 tape;27 990 ribbon",
"""tea|The autumn sampler's tray measures 26 cm across. It has to fit flat in its shipping box.
stock|A complete fall tea assortment weighs 940 grams. The outer carton must support that weight.
packaging|For this autumn gift shipment the sorter refuses ribbon closures. Other kinds are fine.
tea|The subscription boxes weigh just 620 grams.
print|Gift card mockups show a ribbon around the sample tray.
stock|Warehouse staff will need 30 more rolls of tape.
tea|The previous 28 cm tray size for the autumn sampler is no longer accurate.
packaging|The winter tea gift set has a 1,200 gram load.
print|Artwork for the September box has gone to press.
stock|Seasonal gift wrapping runs from Friday through Tuesday.
tea|A late sample has come in with a larger lid.
packaging|A different sorter may be available next week.""")

add("patch","Which maintenance window works for the catalog search migration on Thursday?",
"""Choose the Thursday catalog search deployment slot, index rebuild and rollback staffing|release search
Schedule the catalog cover image migration|catalog
Track search ranking quality after rollout|search
Arrange the support team's evening shift|ops""",
"start hour|duration in minutes|engineers present",">= 18,>= 55,>= 3",
"19 95 4;17 80 5;22 45 4;20 90 2",
"""catalog|Thursday's product lookup change has to wait until the sales desk closes at 18:00.
ops|We measured 55 minutes for a complete search index rebuild. Don't book a shorter change window.
release|Three engineers must be on hand throughout the catalog search cutover so we can reverse it.
release|Catalog image migration starts at 17:00.
search|The old 40-minute estimate for Thursday's search migration has been withdrawn.
ops|Two agents are enough for the late support desk.
search|The quality report covers the top 20 products.
release|Next Monday's test deployment needs five engineers.
catalog|The new filter controls are in the design review queue.
ops|A long support handover has been moved off Thursday.
search|A new rebuild script may take under 50 minutes.
release|A backup engineer offered to cover after dinner.""")

add("studio","Which booth should host the Saturday children's radio play recording?",
"""Reserve Saturday recording space for the children's audio drama and live cast|audio rooms
Book the radio news interview studio on Saturday|audio
Arrange refreshments for the children's theater cast|events
Edit the Sunday podcast feed|media""",
"microphones|booking length in minutes|hourly fee",">= 7,>= 95,<= 66",
"12 120 62;6 130 60;10 85 65;9 110 72",
"""audio|Saturday's radio play has seven children speaking together. Each needs a separate mic.
planning|The kids' drama rehearsal and take require at least 95 minutes in the booth this Saturday.
finance|@owner our radio play recording budget allows no more than 66 per hour for the room.
audio|The Saturday interview only needs two microphones.
rooms|Sunday podcast recording will take two hours.
events|The drama cast has ordered nine sandwiches.
audio|The original 100-minute minimum for the children's recording was superseded.
finance|News interviews have an hourly budget of 55.
media|The producer released a trailer for the radio play.
rooms|Next weekend's auditions need a room with ten microphones.
audio|One cast member might be late.
finance|An extra contribution toward the room bill has been offered.""")

add("train","Which train can take the regional choir to the Sunday matinee?",
"""Choose outbound rail travel for the choir, including departure, arrival and instrument space|travel music
Return choir members home after the matinee|travel
Schedule afternoon choir warmups and stage access|music
Manage regional concert ticket sales|events""",
"departure hour|arrival hour|large luggage slots",">= 8,<= 13,>= 6",
"10 12 9;7 11 8;11 14 7;9 10 5",
"""music|For Sunday's outward trip the last singers get to the station at 08:00. They all travel together.
events|The matinee conductor wants the choir's train to reach town no later than 13:00.
gear|Our six big instrument cases each need their own oversize space on the train to the concert.
travel|The homebound train is booked for 18:00.
music|Choir warmups now start in the smaller rehearsal room.
events|Nine extra audience places went up for sale.
travel|Disregard the old 12:00 arrival limit on the Sunday matinee rail trip.
music|The brass quartet can leave at 07:00.
gear|We need seven lockers at the concert hall.
travel|The matinee audience shuttle has five bicycle racks.
events|The matinee might be delayed.
music|A singer is now offering to take two cases by car.""")

if __name__=='__main__':
    assert len(cases)==12
    for name,rows in [('dev',cases[:2]),('blind',cases[2:])]:
        with (base/(name+'.json')).open('x') as out:
            json.dump(rows,out,ensure_ascii=False,indent=2)
            out.write('\n')
