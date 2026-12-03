import { createRouter, createWebHistory } from "vue-router";
import { sesion } from "@/sesion";
import InicioView from "@/views/InicioView.vue";
import IngresarView from "@/views/IngresarView.vue";
import RegistroView from "@/views/RegistroView.vue";
import DirectorioView from "@/views/DirectorioView.vue";
import CatalogoView from "@/views/CatalogoView.vue";
import PanelView from "@/views/PanelView.vue";
import MisAgentesView from "@/views/MisAgentesView.vue";
import EjecucionesView from "@/views/EjecucionesView.vue";
import ProgramacionesView from "@/views/ProgramacionesView.vue";
import TransferenciasView from "@/views/TransferenciasView.vue";
import AdminView from "@/views/AdminView.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "inicio", component: InicioView },
    { path: "/catalogo", name: "catalogo", component: CatalogoView },
    { path: "/directorio", name: "directorio", component: DirectorioView },
    { path: "/ingresar", name: "ingresar", component: IngresarView },
    { path: "/registro", name: "registro", component: RegistroView },
    { path: "/panel", name: "panel", component: PanelView, meta: { requiereSesion: true } },
    {
      path: "/mis-agentes",
      name: "mis-agentes",
      component: MisAgentesView,
      meta: { requiereSesion: true, roles: ["desarrollador"] },
    },
    {
      path: "/ejecuciones",
      name: "ejecuciones",
      component: EjecucionesView,
      meta: { requiereSesion: true },
    },
    {
      path: "/programaciones",
      name: "programaciones",
      component: ProgramacionesView,
      meta: { requiereSesion: true, roles: ["desarrollador", "empresa"] },
    },
    {
      path: "/transferencias",
      name: "transferencias",
      component: TransferenciasView,
      meta: { requiereSesion: true, roles: ["desarrollador", "empresa"] },
    },
    {
      path: "/admin",
      name: "admin",
      component: AdminView,
      meta: { requiereSesion: true, roles: ["admin"] },
    },
  ],
});

router.beforeEach(async (destino) => {
  await sesion.asegurarCargada();
  if (!destino.meta.requiereSesion) return true;
  if (!sesion.activa()) return { name: "ingresar" };
  if (destino.meta.roles && !destino.meta.roles.includes(sesion.usuario.rol)) {
    return { name: "panel" };
  }
  return true;
});

export default router;
