import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Conversation } from "../../lib/engine/types";
import { fakeEngine, renderScreen } from "../../test/render";
import { HistoryScreen } from "./HistoryScreen";

function conversation(over: Partial<Conversation> = {}): Conversation {
  return {
    id: "c1",
    title: "Poulet rôti au four",
    channel: "app",
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:05:00Z",
    message_count: 4,
    preview: "Bon appétit !",
    ...over,
  };
}

const searchbox = () =>
  screen.getByRole("searchbox", { name: "Rechercher dans les conversations" });

describe("Historique", () => {
  it("cherche par le sens et montre le passage trouvé", async () => {
    const found = conversation({ preview: "Préchauffe le four à 210 degrés.", via: "sens" });
    const { client, calls } = fakeEngine((_method, path) =>
      path.includes("&q=") ? [200, [found]] : [200, [conversation()]],
    );
    renderScreen(<HistoryScreen />, { client });
    expect(await screen.findByText("Bon appétit !")).toBeInTheDocument();
    expect(screen.queryByText(/par le sens/)).not.toBeInTheDocument();

    await userEvent.type(searchbox(), "cuisson gâteau");
    expect(await screen.findByText("Préchauffe le four à 210 degrés.")).toBeInTheDocument();
    expect(screen.getByText(/par le sens/)).toBeInTheDocument();
    const asked = `&q=${encodeURIComponent("cuisson gâteau")}`;
    expect(calls.some((call) => call.path.endsWith(asked))).toBe(true);
  });

  it("ne dit rien de plus pour un résultat trouvé par les mots", async () => {
    const found = conversation({ preview: "… un poulet bien doré …", via: "mots" });
    const { client } = fakeEngine((_method, path) =>
      path.includes("&q=") ? [200, [found]] : [200, [conversation()]],
    );
    renderScreen(<HistoryScreen />, { client });
    await screen.findByText("Bon appétit !");
    await userEvent.type(searchbox(), "poulet");
    expect(await screen.findByText("… un poulet bien doré …")).toBeInTheDocument();
    expect(screen.queryByText(/par le sens/)).not.toBeInTheDocument();
  });

  it("dit quand rien ne parle de la recherche", async () => {
    const { client } = fakeEngine((_method, path) =>
      path.includes("&q=") ? [200, []] : [200, [conversation()]],
    );
    renderScreen(<HistoryScreen />, { client });
    await screen.findByText("Bon appétit !");
    await userEvent.type(searchbox(), "trottinette");
    expect(
      await screen.findByText("Aucune conversation ne parle de « trottinette ».", { exact: false }),
    ).toBeInTheDocument();
  });
});
