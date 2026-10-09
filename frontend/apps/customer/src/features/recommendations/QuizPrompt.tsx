import { useAuthStore, useMe } from "@kleim/api-client";
import { Button, Card } from "@kleim/ui";
import { useState } from "react";
import { Link } from "react-router-dom";
import { QUIZ_SKIPPED_KEY } from "./StyleQuiz";

function skipped(): boolean {
  try {
    return localStorage.getItem(QUIZ_SKIPPED_KEY) === "1";
  } catch {
    return false;
  }
}

/** Onboarding nudge: shown to signed-in customers who have not told us their style yet. */
export function QuizPrompt() {
  const status = useAuthStore((s) => s.status);
  const me = useMe();
  const [hidden, setHidden] = useState(skipped);
  const profile = me.data?.profile;
  if (status !== "authenticated" || hidden || !profile) return null;
  if (profile.preferred_styles?.length || profile.usual_size) return null;
  return (
    <Card>
      <div className="k-stack" style={{ gap: 8 }}>
        <span className="k-strong">Get picks that fit you</span>
        <span className="k-small k-muted">Tell us your style, size and budget. It takes 30 seconds.</span>
        <div className="k-row">
          <Link className="k-btn" to="/quiz">
            Take the quiz
          </Link>
          <Button
            variant="text"
            onClick={() => {
              try {
                localStorage.setItem(QUIZ_SKIPPED_KEY, "1");
              } catch {
                /* ignore */
              }
              setHidden(true);
            }}
          >
            Not now
          </Button>
        </div>
      </div>
    </Card>
  );
}
