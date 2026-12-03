// Estado reactivo de la sesión validado contra el servidor (/api/auth/yo).
// Compatible con cookies HttpOnly: nunca lee document.cookie ni confía en localStorage.
import { reactive } from "vue";
import { api } from "./api";

let promesaCarga = null;

export const sesion = reactive({
  usuario: null,
  cargada: false,

  async asegurarCargada() {
    if (this.cargada) return this.usuario;
    if (!promesaCarga) {
      promesaCarga = this.refrescar().finally(() => {
        promesaCarga = null;
      });
    }
    return promesaCarga;
  },

  async refrescar() {
    try {
      const datos = await api("/auth/yo");
      this.usuario = datos.usuario;
    } catch {
      this.usuario = null;
    } finally {
      this.cargada = true;
    }
    return this.usuario;
  },

  iniciar(usuario) {
    this.usuario = usuario;
    this.cargada = true;
  },

  async salir() {
    await api("/auth/salir", { metodo: "POST" }).catch(() => {});
    this.usuario = null;
    this.cargada = true;
  },

  activa() {
    return this.usuario !== null;
  },
});
