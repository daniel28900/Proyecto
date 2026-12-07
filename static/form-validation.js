function limpiarCamposValidados() {
  document.querySelectorAll("[data-no-numeros]").forEach((campo) => {
    campo.value = campo.value.replace(/[0-9]/g, "");
  });

  document.querySelectorAll("[data-solo-digitos]").forEach((campo) => {
    campo.value = campo.value.replace(/\D/g, "").slice(0, 15);
  });
}

document.addEventListener("input", (evento) => {
  const campo = evento.target;
  if (!(campo instanceof HTMLInputElement)) {
    return;
  }

  if (campo.hasAttribute("data-no-numeros")) {
    campo.value = campo.value.replace(/[0-9]/g, "");
  }

  if (campo.hasAttribute("data-solo-digitos")) {
    campo.value = campo.value.replace(/\D/g, "").slice(0, 15);
  }
});

limpiarCamposValidados();
