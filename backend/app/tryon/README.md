# tryon (M14, proposed)

Virtual try-on: a customer saves one full-body photo, then sees themselves wearing a product before
buying it. See [ADR-016](../../../docs/adr/016-virtual-try-on.md).

- The model (FASHN VTON v1.5, Apache-2.0) runs outside the API, behind `app.integrations.tryon`.
- Supported categories map to the model's three garment types: tops, bottoms and one-pieces
  (dresses, gomesi, kanzu). Shoes, bags and jewellery are not supported.
- The customer's photo is personal data: it is re-encoded without EXIF, stored outside the public
  uploads folder, readable only by its owner and deletable at any time. Results are returned
  directly in the response and never stored.

Files:

- `router.py`: endpoints (no business logic)
- `schemas.py`: request and response models
- `repository.py`: photo storage (files, not tables)
- `service.py`: rules, category mapping, rate limit, calling the adapter
- `tests/`
