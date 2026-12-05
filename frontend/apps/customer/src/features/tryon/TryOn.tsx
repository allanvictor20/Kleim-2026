import { ApiError, useAuthStore } from "@kleim/api-client";
import { BottomSheet, Button, Chip, ChipRow, Icon, useToast } from "@kleim/ui";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import type { ProductDetail } from "../catalog/api";
import {
  type GarmentPhotoType,
  type TryOnResult,
  useDeleteTryOnPhoto,
  useSaveTryOnPhoto,
  useTryOn,
  useTryOnPhoto,
  useTryOnSupport,
} from "./api";

/**
 * "See it on me": the customer saves one full-body photo, then sees themselves wearing this item
 * (ADR-016). Shown only for products the model supports (tops, bottoms, one-pieces).
 */
export function TryOnButton({ product }: { product: ProductDetail }) {
  const support = useTryOnSupport(product.id);
  const status = useAuthStore((s) => s.status);
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  if (!support.data?.supported) return null;

  return (
    <>
      <Button
        variant="outline"
        icon="sparkle"
        full
        onClick={() => (status === "authenticated" ? setOpen(true) : navigate("/profile"))}
      >
        See it on me
      </Button>
      {open ? <TryOnSheet product={product} onClose={() => setOpen(false)} /> : null}
    </>
  );
}

function TryOnSheet({ product, onClose }: { product: ProductDetail; onClose: () => void }) {
  const photo = useTryOnPhoto(true);
  const [changingPhoto, setChangingPhoto] = useState(false);
  const hasPhoto = !!photo.data?.has_photo && !changingPhoto;

  return (
    <BottomSheet open onClose={onClose} title="See it on you">
      {photo.isLoading ? (
        <div className="k-row" style={{ justifyContent: "center", padding: 24 }}>
          <span className="k-spin" aria-label="Loading" />
        </div>
      ) : hasPhoto ? (
        <Generate product={product} onChangePhoto={() => setChangingPhoto(true)} />
      ) : (
        <PhotoStep
          onSaved={() => setChangingPhoto(false)}
          canCancel={changingPhoto}
          onCancel={() => setChangingPhoto(false)}
        />
      )}
    </BottomSheet>
  );
}

/** First visit: explain, give photo tips, upload. */
function PhotoStep({
  onSaved,
  canCancel,
  onCancel,
}: {
  onSaved: () => void;
  canCancel: boolean;
  onCancel: () => void;
}) {
  const save = useSaveTryOnPhoto();
  const input = useRef<HTMLInputElement>(null);
  const toast = useToast();

  const choose = async (file: File | undefined) => {
    if (!file) return;
    try {
      await save.mutateAsync(file);
      onSaved();
    } catch (e) {
      toast(e instanceof ApiError ? e.message : "Couldn’t save your photo. Try again.");
    } finally {
      if (input.current) input.current.value = "";
    }
  };

  return (
    <div className="k-stack" style={{ gap: 12 }}>
      <p className="k-muted">Add one photo of yourself and we’ll show you wearing items before you buy.</p>
      <div className="k-card k-stack" style={{ gap: 4 }}>
        <span className="k-strong">For the best result</span>
        <span className="k-small k-muted">Whole body in the photo, head to feet</span>
        <span className="k-small k-muted">Stand straight, facing the camera, arms by your sides</span>
        <span className="k-small k-muted">Plain background, good light, fitted clothes</span>
      </div>
      <span className="k-small k-muted">
        <Icon name="lock" size={14} /> Only you can see your photo. Delete it any time.
      </span>
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        hidden
        onChange={(e) => void choose(e.target.files?.[0])}
      />
      <Button full icon="camera" loading={save.isPending} onClick={() => input.current?.click()}>
        Add my photo
      </Button>
      {canCancel ? (
        <Button variant="text" full onClick={onCancel}>
          Keep my current photo
        </Button>
      ) : null}
    </div>
  );
}

/** Has a photo: choose how the shop photo shows the item, generate, show the result. */
function Generate({ product, onChangePhoto }: { product: ProductDetail; onChangePhoto: () => void }) {
  const tryOn = useTryOn(product.id);
  const remove = useDeleteTryOnPhoto();
  const toast = useToast();
  const [photoType, setPhotoType] = useState<GarmentPhotoType>("model");
  const [result, setResult] = useState<TryOnResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const seconds = useElapsedSeconds(tryOn.isPending);

  const run = async () => {
    setError(null);
    try {
      setResult(await tryOn.mutateAsync(photoType));
    } catch (e) {
      if (e instanceof ApiError && e.code === "TRYON_PHOTO_REQUIRED") return onChangePhoto();
      setError(e instanceof ApiError ? e.message : "Couldn’t create your picture. Try again.");
    }
  };

  const deletePhoto = async () => {
    try {
      await remove.mutateAsync();
      toast("Your photo was deleted");
    } catch {
      toast("Couldn’t delete your photo. Try again.");
    }
  };

  return (
    <div className="k-stack" style={{ gap: 12 }}>
      {result ? (
        <>
          <img
            src={result.image}
            alt={`You wearing ${product.name}`}
            style={{ width: "100%", borderRadius: "var(--radius-md)", background: "var(--chip)" }}
          />
          <span className="k-small k-muted">
            This shows the look, not the exact fit. You can still try it at the door and pay only for what
            fits.
          </span>
        </>
      ) : (
        <>
          <span className="k-label">How does the shop photo show this item?</span>
          <ChipRow label="Shop photo style">
            <Chip selected={photoType === "model"} onClick={() => setPhotoType("model")}>
              Someone wearing it
            </Chip>
            <Chip selected={photoType === "flat-lay"} onClick={() => setPhotoType("flat-lay")}>
              Laid flat on its own
            </Chip>
          </ChipRow>
        </>
      )}

      {error ? (
        <div className="k-card k-row" role="alert" style={{ gap: 8 }}>
          <Icon name="alert" size={18} />
          <span className="k-small">{error}</span>
        </div>
      ) : null}

      <Button full loading={tryOn.isPending} onClick={() => void run()}>
        {result ? "Try again" : "Show me wearing it"}
      </Button>
      {tryOn.isPending ? (
        <span className="k-small k-muted" aria-live="polite" style={{ textAlign: "center" }}>
          Creating your picture… {seconds}s. This can take up to a minute.
        </span>
      ) : null}

      <div className="k-row k-between">
        <Button variant="text" onClick={onChangePhoto} disabled={tryOn.isPending}>
          Change my photo
        </Button>
        <Button
          variant="text"
          onClick={() => void deletePhoto()}
          loading={remove.isPending}
          disabled={tryOn.isPending}
        >
          Delete my photo
        </Button>
      </div>
    </div>
  );
}

/** Counts seconds while ``running`` so a long wait feels alive. */
function useElapsedSeconds(running: boolean): number {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (!running) return;
    setSeconds(0);
    const timer = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(timer);
  }, [running]);
  return seconds;
}
