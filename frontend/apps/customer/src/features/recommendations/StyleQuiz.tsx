import { ApiError } from "@kleim/api-client";
import { OCCASIONS, SIZES, formatUGX, swatchFor } from "@kleim/types";
import { Button, Chip, ChipRow, PageHeader, Section, SkeletonList, useToast } from "@kleim/ui";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useCatalogTags, useSaveQuiz } from "./api";

const COLOURS = ["black", "white", "red", "navy", "green", "yellow", "pink", "purple", "gold", "beige"];
const BUDGETS = [50_000, 100_000, 200_000, 400_000];
export const QUIZ_SKIPPED_KEY = "kleim.quiz.skipped";

function toggle(list: string[], value: string, max = 8): string[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value].slice(-max);
}

/** Optional 30-second style quiz (SDD §16.3): looks, usual size, budget, occasions. */
export function StyleQuizScreen() {
  const navigate = useNavigate();
  const toast = useToast();
  const tags = useCatalogTags();
  const save = useSaveQuiz();
  const [styles, setStyles] = useState<string[]>([]);
  const [colours, setColours] = useState<string[]>([]);
  const [size, setSize] = useState<string | undefined>();
  const [budget, setBudget] = useState<number | undefined>();
  const [occasions, setOccasions] = useState<string[]>([]);

  const skip = () => {
    try {
      localStorage.setItem(QUIZ_SKIPPED_KEY, "1");
    } catch {
      /* private mode: the prompt may show again, which is harmless */
    }
    navigate("/");
  };
  const submit = () =>
    save.mutate(
      { styles, colours, usual_size: size, budget_max: budget, occasions },
      {
        onSuccess: () => {
          toast("Your picks are ready");
          navigate("/");
        },
        onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t save. Try again."),
      },
    );

  return (
    <>
      <PageHeader
        title="Your style in 30 seconds"
        subtitle="We use this to pick outfits for you. Change it any time."
        back={skip}
      />
      <Section title="Looks you like">
        {tags.isLoading ? (
          <SkeletonList rows={1} />
        ) : (
          <ChipRow label="Styles">
            {(tags.data?.styles ?? []).map((t) => (
              <Chip
                key={t.key}
                selected={styles.includes(t.key)}
                onClick={() => setStyles(toggle(styles, t.key))}
              >
                {t.label}
              </Chip>
            ))}
          </ChipRow>
        )}
      </Section>
      <Section title="Colours you wear">
        <ChipRow label="Colours">
          {COLOURS.map((c) => (
            <Chip key={c} selected={colours.includes(c)} onClick={() => setColours(toggle(colours, c))}>
              <span
                aria-hidden
                style={{
                  display: "inline-block",
                  width: 12,
                  height: 12,
                  borderRadius: 6,
                  background: swatchFor(c),
                  border: "1px solid var(--line)",
                  marginRight: 6,
                }}
              />
              {c}
            </Chip>
          ))}
        </ChipRow>
      </Section>
      <Section title="Usual size">
        <ChipRow label="Size">
          {SIZES.map((s) => (
            <Chip key={s} selected={size === s} onClick={() => setSize(size === s ? undefined : s)}>
              {s}
            </Chip>
          ))}
        </ChipRow>
      </Section>
      <Section title="Budget per item">
        <ChipRow label="Budget">
          {BUDGETS.map((b) => (
            <Chip key={b} selected={budget === b} onClick={() => setBudget(budget === b ? undefined : b)}>
              Up to {formatUGX(b)}
            </Chip>
          ))}
        </ChipRow>
      </Section>
      <Section title="What you dress for">
        <ChipRow label="Occasions">
          {OCCASIONS.map((o) => (
            <Chip
              key={o.key}
              selected={occasions.includes(o.key)}
              onClick={() => setOccasions(toggle(occasions, o.key, 9))}
            >
              {o.label}
            </Chip>
          ))}
        </ChipRow>
      </Section>
      <div className="k-sticky-bar k-row">
        <Button variant="text" onClick={skip}>
          Skip
        </Button>
        <Button
          full
          loading={save.isPending}
          disabled={!styles.length && !colours.length && !size && !budget && !occasions.length}
          onClick={submit}
        >
          Show my picks
        </Button>
      </div>
    </>
  );
}
