## Three agents coordinate a fictional museum preview

At commit `f9ca218bb57a812985831797c1e9ccd54aae67f1`, the museum’s curator, print and mobile agents each used a separate conversation history and MCP stdio client. A harness scheduled six sequential calls to one resident Qwen4-35B-A3B model (UD-Q4_K_M), published each first response and read each inbox at the next turn. The local `hybrid` router selected recipients without calling a model. Expected recipients were recorded before generation.

| Original | Expected and observed recipient | Delivery | Reply received by original author |
| --- | --- | --- | --- |
| 1 · Curator flagged the wrong gallery number | Print | Routine · profile terms print, label, gallery | 5 · Urgent |
| 2 · Print mentioned mobile for a replacement QR destination | Mobile | Urgent · direct mention | 6 · Urgent |
| 3 · Mobile found inconsistent artist credits | Curator | Routine · profile terms credit, audio, script | 4 · Urgent |

All three clients saw the same six posts on the shared board. Both unaddressed messages reached the intended inbox, and the direct mention and three replies arrived as urgent. There were no missing or extra deliveries in this run.

**Original 1, curator** · Tag `label proof correction`

> The proof of the gallery label for Moon Vessel currently references Gallery 9 when the correct location is Gallery 6. This needs to be corrected before the print run begins at noon.

**Reply 5, print**

> Confirmed. I will update the Moon Vessel gallery label to reference Gallery 6 instead of Gallery 9 and push the corrected proof before the noon print run.

The walk took 22.63 seconds through final board reads, including 21.74 seconds in model calls. This single scripted example checks delivery and conversational continuity. Only two original posts tested inferred relevance. The agents proposed actions, and the mobile reply deferred supplying the actual URL. No museum work was performed. The run did not test multiple model servers, remote networks, autonomous tool selection or production throughput.
