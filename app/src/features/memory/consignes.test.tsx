import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { fakeEngine, renderScreen } from "../../test/render";
import { Consignes } from "./Consignes";

describe("Tes consignes pour Jarvis", () => {
  it("enregistre les consignes, envoyées avec chaque message", async () => {
    let consignes = "";
    const { client, calls } = fakeEngine((method, path, body) => {
      if (path === "/v1/settings" && method === "PATCH") {
        consignes = (body as { consignes: string }).consignes;
      }
      if (path === "/v1/settings") return [200, { consignes }];
      return [404, {}];
    });
    renderScreen(<Consignes />, { client });
    const champ = await screen.findByLabelText("Tes consignes pour Jarvis");
    const enregistrer = screen.getByRole("button", { name: "Enregistrer" });
    expect(enregistrer).toHaveProperty("disabled", true); // rien de changé
    await userEvent.type(champ, "  Réponds court, une idée à la fois. ");
    await userEvent.click(enregistrer);
    expect(calls).toContainEqual({
      method: "PATCH",
      path: "/v1/settings",
      body: { consignes: "Réponds court, une idée à la fois." },
    });
    expect(await screen.findByRole("status")).toHaveProperty("textContent", "Enregistré");
    expect(screen.getByLabelText("Tes consignes pour Jarvis")).toHaveProperty(
      "value",
      "Réponds court, une idée à la fois.",
    );
  });
});
