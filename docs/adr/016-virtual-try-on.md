# ADR-016: Virtual try-on with an open-source model behind an adapter

- **Status:** Proposed
- **Date:** 2026-12-03
- **Deciders:** Allan Victor (proposer); needs team lead and backend lead approval (SDD change control)
- **Related:** CONTRIBUTING §8; new module `tryon` (proposed M14); API Specification §5 error catalogue (three new codes)

## Context

Shoppers on Kleim choose clothes from boutique photos, then try them on at the door. Many return items because they can't picture themselves in them. Showing customers **themselves** wearing an item before they order should increase confidence and reduce returns at the door.

Constraints:

- **Cost.** We cannot pay per image during the pilot.
- **Licence.** Most open try-on models (CatVTON, IDM-VTON) are non-commercial only.
- **Hardware.** The model needs an NVIDIA graphics card; our API host has none.
- **Privacy.** A full-body photo is sensitive personal data.

## Decision

Add a `tryon` module. Its model runs **outside** the API, behind an adapter in `app.integrations.tryon`, following the same pattern as SMS and storage.

**Model.** FASHN VTON v1.5 (Apache-2.0, so commercial use is allowed; about 1 billion parameters). It supports three garment types: tops, bottoms and one-pieces.

**Providers:**
- `fake` is the default in development and tests. It pastes the garment onto the photo, so the UI works without a graphics card.
- `gradio` calls a server exposing the model's Gradio API. During the pilot this is the free Kaggle notebook (`infra/tryon/virtual_tryon_free.ipynb`, Cell 5; see `infra/tryon/README.md`) on a free T4 card. Later it will be a rented card running the same code.
- The server's `tryon` endpoint takes, in order: person image, garment image, category, photo type and steps.

**Supported products.** Products are supported when they are active, from an active store, have a photo, and are in one of these categories:

| Categories | Garment type |
| --- | --- |
| women-tops, men-shirts, men-suits (the blazer) | tops |
| women-skirts, women-trousers, men-trousers | bottoms |
| women-dresses, women-traditional (gomesi), men-traditional (kanzu) | one-pieces |

Shoes, bags and jewellery are not supported.

**Endpoints** (customers only, except the support check):

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/me/try-on/photo` | Has the customer saved a photo? |
| `PUT` | `/me/try-on/photo` | Save or replace it (multipart) |
| `DELETE` | `/me/try-on/photo` | Delete it |
| `GET` | `/products/{id}/try-on` | Can this product be tried on? Public |
| `POST` | `/products/{id}/try-on` | Generate; body `{photo_type: "model" \| "flat-lay"}` |

**Privacy.** The photo is re-encoded, which drops EXIF data including GPS location. It is stored as `TRYON_PHOTO_DIR/<user_id>.jpg`, outside the public `/uploads` folder, readable only by its owner and deletable at any time. Generated images are returned in the response as a data URL and **never stored**.

**Errors.** Three new catalogue codes:
- `TRYON_PHOTO_REQUIRED` (409)
- `TRYON_NOT_SUPPORTED` (409)
- `TRYON_UNAVAILABLE` (503): the server is off, failed or timed out

**Limits.** `TRYON_HOURLY_LIMIT` (default 10) generations per customer per hour, using the shared Redis rate limiter. Each request times out after `TRYON_TIMEOUT_SECONDS` (default 180).

## Consequences

**Positive:**
- No cost per image.
- Commercially usable licence.
- The provider can be swapped (Kaggle, a rented card, or a paid API) by changing settings only.
- The frontend can be built and tested with the fake provider.

**Negative:**
- During the pilot, try-on works only while someone keeps the Kaggle notebook running. The link changes every session, so `TRYON_GRADIO_URL` must be updated each time. A free T4 takes roughly 30–90 seconds per image and serves one person at a time.
- Requests are synchronous and long. That's acceptable for a pilot; it ties up a worker connection while generating.
- Photos are files on the API's disk, which doesn't survive redeploys on hosts with temporary disks such as Render.
- The result shows the **look**, not the **fit**: it can't tell whether a size will fit.
- Quality is weaker for sitting poses, loose or long garments over different originals, and traditional wear the model rarely saw in training.

**Follow-up:**
- Move generation to an ARQ job with a progress event over SSE (ADR-009) before public launch.
- Store photos in private Cloudinary (or another private bucket) with signed URLs.
- Delete the try-on photo when an account is deleted (M12 privacy).
- Add the three error codes to the API Specification document.
- Rent a graphics card, or use FASHN's paid API, when usage grows.
- Measure whether try-on users return fewer items at the door.

## Alternatives considered

| Option | Why not chosen |
| --- | --- |
| Paid try-on API (fal.ai FASHN, Kling Kolors) | About USD 0.075 per image; not affordable for the pilot. The adapter makes it a settings change later |
| CatVTON / IDM-VTON / OOTDiffusion | Non-commercial licences (or unclear for OOTDiffusion); IDM-VTON also needs a 26 GB card |
| Run the model inside the API container | No graphics card on the API host; a 1-billion-parameter model on a processor would take minutes per image |
| Store generated images | No product need yet, and it would be more personal data to protect |
| Generate fully animated try-on videos | Far slower and costlier; still images answer "will it look good on me?" |
