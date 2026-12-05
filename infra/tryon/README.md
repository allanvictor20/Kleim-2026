# Try-on model server (pilot)

Kleim's virtual try-on (ADR-016) calls a FASHN VTON v1.5 server through its Gradio API. During the
pilot that server is `virtual_tryon_free.ipynb`, running on a free Kaggle T4 graphics card.

## Start it

1. On kaggle.com: **Create → New Notebook → File → Import Notebook**, choose `virtual_tryon_free.ipynb`.
2. Right-hand panel: **Accelerator → GPU T4 x2**, **Internet → On**, **Persistence → Files only**.
3. Run **Cell 1** (setup), **Cell 2** (load the model), then **Cell 5** (web page and API).
4. Copy the link ending in `.gradio.live` that Cell 5 prints.

## Point the API at it

In `.env`:

```
TRYON_PROVIDER=gradio
TRYON_GRADIO_URL=https://xxxxxxxx.gradio.live
```

Restart the API. The link changes every Kaggle session, so update it each time. While the notebook
is off, customers see "Try-on is not available right now" (`TRYON_UNAVAILABLE`).

## Contract

Cell 5 exposes `api_name="tryon"` with inputs, in order: person image, garment image, category
(`tops`, `bottoms`, `one-pieces`), garment photo type (`model`, `flat-lay`) and sampling steps
(20–50). It returns the generated image. `app/integrations/tryon` and its tests depend on this order.

## Limits

- A free T4 takes roughly 30–90 seconds per image and serves one request at a time.
- Kaggle gives 30 free graphics card hours a week. Stop the session when you're done.
- Development and tests use `TRYON_PROVIDER=fake`, which needs no graphics card.
