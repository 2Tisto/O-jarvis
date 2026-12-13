import type { Conversation } from "../../lib/engine/types";
import styles from "./SearchVia.module.css";

/** Pendant une recherche : un résultat trouvé par le sens ne contient pas forcément les mots
 * tapés, on dit donc pourquoi il est là. Trouvé par les mots, son aperçu les montre déjà. */
export function SearchVia({ via }: { via: Conversation["via"] }) {
  if (via !== "sens") return null;
  return <span className={styles.via}> · par le sens</span>;
}
