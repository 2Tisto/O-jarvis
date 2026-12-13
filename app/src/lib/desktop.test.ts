import { describe, expect, it, vi } from "vitest";

const invoke = vi.hoisted(() => vi.fn(() => Promise.resolve(null)));

// Dans l'app installée (AppImage) : la coque Tauri répond aux commandes.
vi.mock("./engine/connection", async (original) => ({
  ...(await original<object>()),
  runtime: "tauri",
}));
vi.mock("@tauri-apps/api/core", async (original) => ({
  ...(await original<object>()),
  invoke,
}));

const { installShortcutLauncher, useShortcutStore } = await import("./desktop");

describe("Raccourci global depuis l'AppImage (#25)", () => {
  it("installe le lanceur sur demande, puis attend la confirmation d'Ubuntu", async () => {
    useShortcutStore.setState({ status: { state: "lanceur_absent", trigger: null, error: null } });
    await installShortcutLauncher();
    expect(invoke).toHaveBeenCalledWith("shortcut_install_launcher");
    expect(useShortcutStore.getState().status.state).toBe("demande");
  });

  it("garde l'état si la coque refuse", async () => {
    useShortcutStore.setState({ status: { state: "lanceur_absent", trigger: null, error: null } });
    invoke.mockImplementationOnce(() => Promise.reject(new Error("lanceur non écrit")));
    await expect(installShortcutLauncher()).rejects.toThrow("lanceur non écrit");
    expect(useShortcutStore.getState().status.state).toBe("lanceur_absent");
  });
});
