import { Globe, LogIn } from "lucide-react";
import { useId, useMemo, useState, type SyntheticEvent } from "react";

import { Button } from "../../components/Button";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { ErrorState, LoadingState } from "../../components/States";
import { describeError } from "../../lib/engine/client";
import {
  useBrowser,
  useBrowserDomains,
  useBrowserLogin,
  useImportCookies,
  useImportManyCookies,
  useRevokeAllCookies,
  useRevokeCookies,
} from "../../lib/engine/queries";
import { useEngineOnline } from "../../lib/engine/store";
import { PreferenceSwitch } from "./PreferenceControls";
import type { BrowserGrant, BrowserState } from "../../lib/engine/types";
import { formatRelative } from "../../lib/format";
import styles from "./SettingsScreen.module.css";

const SOURCE_LABEL: Record<string, string> = {
  connexion: "connexion dans sa fenêtre",
  chrome: "importés de Google Chrome",
  chromium: "importés de Chromium",
  brave: "importés de Brave",
};

function LoginBlock({ state, disabled }: { state: BrowserState; disabled: boolean }) {
  const [site, setSite] = useState("");
  const login = useBrowserLogin();
  const inputId = useId();
  const submit = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!site.trim()) return;
    login.mutate({ action: "start", url: site.trim() });
  };
  return (
    <div className={styles.secret}>
      <div className={styles.secretText}>
        <p className={styles.secretLabel}>Te connecter à un site</p>
        <p className={styles.secretHelp}>
          Une fenêtre du navigateur de Jarvis s&apos;ouvre : tu t&apos;y connectes toi-même, puis tu
          la fermes. Jarvis garde la session de ce site seulement, jamais ton mot de passe.
        </p>
      </div>
      {state.login_domain ? (
        <div className={styles.blockForm} role="status">
          <p className={styles.note}>
            Fenêtre ouverte sur <strong>{state.login_domain}</strong>. Connecte-toi, puis ferme-la
            ou clique sur « Terminer ».
          </p>
          <Button
            variant="primary"
            size="sm"
            busy={login.isPending}
            onClick={() => {
              login.mutate({ action: "finish" });
            }}
          >
            Terminer
          </Button>
        </div>
      ) : (
        <form className={styles.blockForm} onSubmit={submit}>
          <label htmlFor={inputId} className="visually-hidden">
            Site où te connecter
          </label>
          <input
            id={inputId}
            className={styles.input}
            type="text"
            inputMode="url"
            spellCheck={false}
            placeholder="ex. github.com"
            value={site}
            disabled={disabled}
            onChange={(e) => {
              setSite(e.target.value);
            }}
          />
          <Button
            type="submit"
            size="sm"
            icon={<LogIn />}
            busy={login.isPending}
            disabled={disabled}
          >
            Ouvrir la fenêtre
          </Button>
        </form>
      )}
      {login.isError && (
        <p className={styles.ko} role="alert">
          {describeError(login.error)}
        </p>
      )}
    </div>
  );
}

function ImportBlock({ state, disabled }: { state: BrowserState; disabled: boolean }) {
  const [source, setSource] = useState(state.sources[0]?.id ?? "");
  const [domain, setDomain] = useState("");
  const [allowed, setAllowed] = useState(false);
  const importCookies = useImportCookies();
  const ids = { source: useId(), domain: useId(), consent: useId() };
  const submit = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!allowed || !domain.trim() || !source) return;
    importCookies.mutate(
      { source, domain: domain.trim() },
      {
        onSuccess: () => {
          setDomain("");
          setAllowed(false);
        },
      },
    );
  };
  return (
    <div className={styles.secret}>
      <div className={styles.secretText}>
        <p className={styles.secretLabel}>Importer les cookies d&apos;un domaine</p>
        <p className={styles.secretHelp}>
          Seuls les cookies du domaine choisi sont lus dans ton navigateur. Ils restent chiffrés sur
          cette machine et ne sont jamais envoyés à un modèle.
        </p>
      </div>
      {state.sources.length === 0 ? (
        <p className={styles.note}>Aucun profil Chrome, Chromium ou Brave trouvé.</p>
      ) : (
        <form className={styles.importForm} onSubmit={submit}>
          <label htmlFor={ids.source} className={styles.fieldLabel}>
            Navigateur
          </label>
          <select
            id={ids.source}
            className={`${styles.input} ${styles.select}`}
            value={source}
            disabled={disabled}
            onChange={(e) => {
              setSource(e.target.value);
            }}
          >
            {state.sources.map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
          </select>
          <label htmlFor={ids.domain} className={styles.fieldLabel}>
            Domaine
          </label>
          <input
            id={ids.domain}
            className={styles.input}
            type="text"
            spellCheck={false}
            placeholder="ex. github.com"
            value={domain}
            disabled={disabled}
            onChange={(e) => {
              setDomain(e.target.value);
            }}
          />
          <label htmlFor={ids.consent} className={styles.consent}>
            <input
              id={ids.consent}
              type="checkbox"
              checked={allowed}
              disabled={disabled}
              onChange={(e) => {
                setAllowed(e.target.checked);
              }}
            />
            J&apos;autorise Jarvis à utiliser ma session sur ce domaine (chaque visite me sera
            soumise).
          </label>
          <Button
            type="submit"
            size="sm"
            variant="primary"
            busy={importCookies.isPending}
            disabled={disabled || !allowed || !domain.trim()}
          >
            Importer
          </Button>
        </form>
      )}
      {importCookies.isError && (
        <p className={styles.ko} role="alert">
          {describeError(importCookies.error)}
        </p>
      )}
      {importCookies.isSuccess && (
        <p className={styles.ok} role="status">
          {importCookies.data.count} cookie{importCookies.data.count > 1 ? "s" : ""} de{" "}
          {importCookies.data.domain} importé{importCookies.data.count > 1 ? "s" : ""}.
        </p>
      )}
    </div>
  );
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n > 1 ? "s" : ""}`;
}

function ImportManyBlock({ state, disabled }: { state: BrowserState; disabled: boolean }) {
  const [source, setSource] = useState(state.sources[0]?.id ?? "");
  const [listed, setListed] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [understood, setUnderstood] = useState(false);
  const sites = useBrowserDomains(listed);
  const importMany = useImportManyCookies();
  const ids = { source: useId(), filter: useId(), understood: useId() };
  const all = useMemo(() => sites.data ?? [], [sites.data]);
  const visible = all.filter((s) => s.domain.includes(filter.trim().toLowerCase()));
  const picked = all.filter((s) => chosen.has(s.domain));
  // Tous les domaines du profil : niveau 3, double confirmation (case ci-dessous + fenêtre).
  const everything = all.length > 1 && picked.length === all.length;
  const sensitive = picked.filter((s) => s.sensitive);
  const toggle = (domain: string, on: boolean) => {
    setChosen((current) => {
      const next = new Set(current);
      if (on) next.add(domain);
      else next.delete(domain);
      return next;
    });
    setUnderstood(false);
  };
  const selectAll = () => {
    // Les domaines sensibles restent décochés : on les coche un par un, en connaissance.
    setChosen(new Set(all.filter((s) => !s.sensitive).map((s) => s.domain)));
    setUnderstood(false);
  };
  if (state.sources.length === 0) return null;
  return (
    <div className={styles.secret}>
      <div className={styles.secretText}>
        <p className={styles.secretLabel}>Importer plusieurs domaines</p>
        <p className={styles.secretHelp}>
          La liste des domaines de ton profil est lue sans aucune valeur de cookie. Tu coches les
          domaines voulus, puis tu valides une seule fois : chaque domaine est nommé dans la
          confirmation et noté au journal.
        </p>
      </div>
      <div className={styles.blockForm}>
        <label htmlFor={ids.source} className="visually-hidden">
          Profil à lister
        </label>
        <select
          id={ids.source}
          className={`${styles.input} ${styles.select}`}
          value={source}
          disabled={disabled}
          onChange={(e) => {
            setSource(e.target.value);
            setListed(null);
            setChosen(new Set());
          }}
        >
          {state.sources.map((s) => (
            <option key={s.id} value={s.id}>
              {s.label}
            </option>
          ))}
        </select>
        <Button
          size="sm"
          disabled={disabled || !source}
          busy={sites.isFetching}
          onClick={() => {
            setListed(source);
            setChosen(new Set());
            setUnderstood(false);
          }}
        >
          Lister les domaines
        </Button>
      </div>
      {sites.isError && (
        <p className={styles.ko} role="alert">
          {describeError(sites.error)}
        </p>
      )}
      {listed && sites.data && (
        <>
          {all.length === 0 ? (
            <p className={styles.note}>Aucun cookie dans ce profil.</p>
          ) : (
            <>
              <div className={styles.blockForm}>
                <label htmlFor={ids.filter} className="visually-hidden">
                  Filtrer les domaines
                </label>
                <input
                  id={ids.filter}
                  className={styles.input}
                  type="search"
                  spellCheck={false}
                  placeholder="Filtrer (ex. notion)"
                  value={filter}
                  onChange={(e) => {
                    setFilter(e.target.value);
                  }}
                />
                <Button size="sm" variant="ghost" disabled={disabled} onClick={selectAll}>
                  Tout sélectionner
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={disabled || chosen.size === 0}
                  onClick={() => {
                    setChosen(new Set());
                    setUnderstood(false);
                  }}
                >
                  Tout décocher
                </Button>
              </div>
              <ul className={styles.siteList} aria-label="Domaines du profil">
                {visible.map((site) => (
                  <li key={site.domain}>
                    <label className={styles.consent}>
                      <input
                        type="checkbox"
                        checked={chosen.has(site.domain)}
                        disabled={disabled}
                        onChange={(e) => {
                          toggle(site.domain, e.target.checked);
                        }}
                      />
                      <span>
                        {site.domain}{" "}
                        <span className={styles.siteMeta}>· {plural(site.count, "cookie")}</span>
                        {site.sensitive && <span className={styles.toolTag}>sensible</span>}
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
              {chosen.size > 1 && (
                <p className={styles.note} role="status">
                  {plural(chosen.size, "domaine")} choisi{chosen.size > 1 ? "s" : ""} : Jarvis
                  pourra utiliser ta session sur chacun (chaque visite te sera soumise).
                  {sensitive.length > 0 &&
                    ` Dont ${plural(sensitive.length, "domaine")} sensible${sensitive.length > 1 ? "s" : ""} (banque, messagerie ou compte administrateur).`}
                </p>
              )}
              {everything && (
                <label htmlFor={ids.understood} className={styles.consent}>
                  <input
                    id={ids.understood}
                    type="checkbox"
                    checked={understood}
                    disabled={disabled}
                    onChange={(e) => {
                      setUnderstood(e.target.checked);
                    }}
                  />
                  Je comprends : ce sont tous les domaines de ce profil, sensibles compris.
                </label>
              )}
              <ConfirmDialog
                trigger={
                  <Button
                    size="sm"
                    variant="primary"
                    busy={importMany.isPending}
                    disabled={disabled || picked.length === 0 || (everything && !understood)}
                  >
                    Importer la sélection…
                  </Button>
                }
                title={`Importer ${plural(picked.length, "domaine")} ?`}
                description={
                  everything
                    ? "Tous les domaines de ce profil : Jarvis pourra utiliser ta session sur chacun. Seconde confirmation."
                    : "Jarvis pourra utiliser ta session sur chacun de ces domaines ; chaque visite te sera soumise."
                }
                confirmLabel="Importer"
                onConfirm={() => {
                  importMany.mutate(
                    {
                      source: listed,
                      domains: picked.map((s) => s.domain),
                      double_confirm: everything,
                    },
                    {
                      onSuccess: () => {
                        setChosen(new Set());
                        setUnderstood(false);
                      },
                    },
                  );
                }}
              >
                <ul aria-label="Domaines à importer">
                  {picked.map((s) => (
                    <li key={s.domain}>
                      {s.domain}
                      {s.sensitive ? " — sensible" : ""}
                    </li>
                  ))}
                </ul>
              </ConfirmDialog>
            </>
          )}
        </>
      )}
      {importMany.isError && (
        <p className={styles.ko} role="alert">
          {describeError(importMany.error)}
        </p>
      )}
      {importMany.isSuccess && (
        <div role="status">
          <p className={styles.ok}>
            {plural(importMany.data.imported.length, "domaine")} importé
            {importMany.data.imported.length > 1 ? "s" : ""}.
          </p>
          {Object.entries(importMany.data.failed).map(([domain, why]) => (
            <p key={domain} className={styles.ko}>
              {domain} : {why}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

function RevokeAll({ count, disabled }: { count: number; disabled: boolean }) {
  const revokeAll = useRevokeAllCookies();
  return (
    <div className={styles.blockForm}>
      <ConfirmDialog
        trigger={
          <Button size="sm" variant="ghost" disabled={disabled} busy={revokeAll.isPending}>
            Tout révoquer
          </Button>
        }
        title={`Révoquer les ${count} domaines ?`}
        description="Jarvis efface tous les cookies importés et n'utilisera plus aucune de tes sessions. Tu pourras en réautoriser plus tard."
        confirmLabel="Tout révoquer"
        cancelLabel="Garder"
        onConfirm={() => {
          revokeAll.mutate();
        }}
      />
      {revokeAll.isError && (
        <p className={styles.ko} role="alert">
          {describeError(revokeAll.error)}
        </p>
      )}
    </div>
  );
}

function GrantRow({ grant, disabled }: { grant: BrowserGrant; disabled: boolean }) {
  const revoke = useRevokeCookies();
  return (
    <li className={styles.secret}>
      <div className={styles.grantHead}>
        <Globe className={styles.secretIcon} aria-hidden="true" />
        <div className={styles.secretText}>
          <p className={styles.secretLabel}>{grant.domain}</p>
          <p className={styles.secretHelp}>
            {SOURCE_LABEL[grant.source] ?? grant.source} · {grant.count} cookie
            {grant.count > 1 ? "s" : ""} · {formatRelative(grant.imported_at)}
          </p>
        </div>
        <ConfirmDialog
          trigger={
            <Button size="sm" variant="ghost" disabled={disabled} busy={revoke.isPending}>
              Révoquer
            </Button>
          }
          title={`Révoquer l'accès à ${grant.domain} ?`}
          description="Jarvis efface ses cookies pour ce domaine et n'y utilisera plus ta session. Tu pourras le reconnecter plus tard."
          confirmLabel="Révoquer"
          cancelLabel="Garder"
          onConfirm={() => {
            revoke.mutate(grant.domain);
          }}
        />
      </div>
      {revoke.isError && (
        <p className={styles.ko} role="alert">
          {describeError(revoke.error)}
        </p>
      )}
    </li>
  );
}

export function BrowserSection() {
  const browser = useBrowser();
  const online = useEngineOnline();
  if (!online && !browser.data)
    return <p className={styles.note}>Disponible dès que le moteur répondra.</p>;
  if (browser.isPending) return <LoadingState label="Lecture des autorisations…" />;
  if (browser.isError)
    return (
      <ErrorState
        message={describeError(browser.error)}
        onRetry={() => {
          void browser.refetch();
        }}
      />
    );
  const state = browser.data;
  const disabled = !online;
  return (
    <>
      <p className={styles.groupDescription}>
        Jarvis a son propre navigateur. Il lit les pages sans tes cookies. Sur un domaine que tu
        autorises ici, il utilise ta session : chaque visite devient une action (niveau 2) que tu
        valides.
      </p>
      <PreferenceSwitch
        name="browser_visible"
        label="Montrer le navigateur de Jarvis"
        hint="Chromium s'ouvre en fenêtre : tu vois chaque page, chaque clic, chaque champ rempli. Rien ne change aux validations."
      />
      <div className={styles.group}>
        <div>
          <h3 className={styles.groupTitle}>Autoriser un domaine</h3>
          <p className={styles.groupDescription}>Deux façons, toujours à ton initiative.</p>
        </div>
        <div className={styles.secrets}>
          <LoginBlock state={state} disabled={disabled} />
          <ImportBlock key={state.sources.length} state={state} disabled={disabled} />
          <ImportManyBlock key={`many-${state.sources.length}`} state={state} disabled={disabled} />
        </div>
      </div>
      <div className={styles.group}>
        <div>
          <h3 className={styles.groupTitle}>Domaines autorisés</h3>
          <p className={styles.groupDescription}>Révocables à tout moment.</p>
        </div>
        {state.grants.length === 0 ? (
          <p className={styles.note}>Aucun : Jarvis navigue sans aucune de tes sessions.</p>
        ) : (
          <>
            <ul className={styles.secrets} aria-label="Domaines autorisés">
              {state.grants.map((grant) => (
                <GrantRow key={grant.domain} grant={grant} disabled={disabled} />
              ))}
            </ul>
            {state.grants.length > 1 && (
              <RevokeAll count={state.grants.length} disabled={disabled} />
            )}
          </>
        )}
      </div>
    </>
  );
}
