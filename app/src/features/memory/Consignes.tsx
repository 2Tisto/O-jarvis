import { useId, useState, type SyntheticEvent } from "react";

import { Button } from "../../components/Button";
import { describeError } from "../../lib/engine/client";
import { usePreferences, useUpdatePreferences } from "../../lib/engine/queries";
import styles from "./Consignes.module.css";

type Mise = ReturnType<typeof useUpdatePreferences>;

/**
 * Tes consignes pour Jarvis (« réponds court, une idée à la fois ») : envoyées avec chaque
 * message, jamais comparées, oubliées ni réécrites par la mémoire.
 */
export function Consignes() {
  const preferences = usePreferences();
  const update = useUpdatePreferences();
  if (!preferences.data) return null;
  const saved = preferences.data.consignes ?? "";
  // Une nouvelle valeur enregistrée repart d'un champ neuf.
  return <ConsignesForm key={saved} saved={saved} update={update} />;
}

function ConsignesForm({ saved, update }: { saved: string; update: Mise }) {
  const [text, setText] = useState(saved);
  const fieldId = useId();
  const hintId = useId();
  const changed = text.trim() !== saved.trim();

  const submit = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    update.mutate({ consignes: text.trim() });
  };

  return (
    <form className={styles.consignes} onSubmit={submit}>
      <label htmlFor={fieldId} className={styles.label}>
        Tes consignes pour Jarvis
      </label>
      <p id={hintId} className={styles.hint}>
        Envoyées avec chaque message. Jamais oubliées ni réécrites par Jarvis.
      </p>
      <textarea
        id={fieldId}
        aria-describedby={hintId}
        className={styles.textarea}
        rows={3}
        maxLength={4000}
        placeholder="Ex. : Réponds court, une idée à la fois."
        value={text}
        onChange={(e) => {
          setText(e.target.value);
        }}
      />
      <div className={styles.actions}>
        <Button
          type="submit"
          size="sm"
          variant="primary"
          busy={update.isPending}
          disabled={!changed || update.isPending}
        >
          Enregistrer
        </Button>
        {update.isSuccess && !changed && (
          <span className={styles.ok} role="status">
            Enregistré
          </span>
        )}
      </div>
      {update.isError && (
        <p className={styles.error} role="alert">
          {describeError(update.error)}
        </p>
      )}
    </form>
  );
}
