// Adapted from YvanCastilloQuezada/sicl-web@a7707cd502e1c99d4f24e3938d7708cbda8fec7d
// Original: client/src/pages/ArkiAiLabPage.test.tsx
// @vitest-environment jsdom
import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import TrainingFineTuningPage from "./TrainingFineTuningPage";

describe("TrainingFineTuningPage — IA-LAB workspace", () => {
  it("renders the final configuration-oriented fine-tuning workspace", () => {
    render(<TrainingFineTuningPage />);
    expect(screen.getByRole("heading", { name: /Afinamiento de modelos IA/i })).toBeTruthy();
    expect(screen.getByRole("navigation", { name: /Secciones de afinamiento/i })).toBeTruthy();
    expect(screen.getByText(/EJECUCIÓN BLOQUEADA/i)).toBeTruthy();
  });

  it("shows model inventory without claiming GGUF files are trainable", () => {
    render(<TrainingFineTuningPage />);
    fireEvent.click(screen.getAllByRole("button", { name: /Modelos base/i })[0]);
    expect(screen.getByText(/Gemma 4 Coder 12B/i)).toBeTruthy();
    expect(screen.getAllByText(/ENTRENAMIENTO NO VERIFICADO/i).length).toBeGreaterThan(0);
  });

  it("does not prepare a training configuration without a dataset", () => {
    render(<TrainingFineTuningPage />);
    fireEvent.click(screen.getAllByRole("button", { name: /Afinamiento/i })[0]);
    fireEvent.click(screen.getByRole("button", { name: /Validar borrador de configuración/i }));
    expect(screen.getByRole("status").textContent).toMatch(/Falta seleccionar un dataset/i);
  });

  it("requires dataset governance acknowledgement before preparing a draft", () => {
    render(<TrainingFineTuningPage />);
    fireEvent.click(screen.getAllByRole("button", { name: /Afinamiento/i })[0]);
    fireEvent.change(screen.getByPlaceholderText(/arki-instruct-v001/i), { target: { value: "arki-test-v001" } });
    fireEvent.click(screen.getByRole("button", { name: /Validar borrador de configuración/i }));
    expect(screen.getByRole("status").textContent).toMatch(/procedencia, permisos y particiones/i);
  });

  it("prepares only a local draft and never starts a training job", () => {
    render(<TrainingFineTuningPage />);
    fireEvent.click(screen.getAllByRole("button", { name: /Afinamiento/i })[0]);
    fireEvent.change(screen.getByPlaceholderText(/arki-instruct-v001/i), { target: { value: "arki-test-v001" } });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /Validar borrador de configuración/i }));
    expect(screen.getByRole("status").textContent).toMatch(/No se ha enviado ningún job ni se ha iniciado entrenamiento/i);
  });

  it("exposes evaluation and version registry without fabricating results", () => {
    render(<TrainingFineTuningPage />);
    fireEvent.click(screen.getAllByRole("button", { name: /Evaluación/i })[0]);
    expect(screen.getByText("No conectado")).toBeTruthy();
    fireEvent.click(screen.getAllByRole("button", { name: /Versiones/i })[0]);
    expect(screen.getByText(/Sin versiones registradas/i)).toBeTruthy();
  });
});
