<script setup>
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { sesion } from "@/sesion";
import { api } from "@/api";

const router = useRouter();
const nombreCaso = ref("AI Agent Marketplace");

onMounted(async () => {
  await sesion.asegurarCargada();
  try {
    nombreCaso.value = (await api("/config")).nombre;
  } catch {
    /* Mantener nombre por defecto si falla la consulta inicial. */
  }
});

async function salir() {
  await sesion.salir();
  router.push({ name: "inicio" });
}
</script>

<template>
  <nav class="navbar navbar-expand-lg navbar-dark bg-dark mb-4 shadow-sm">
    <div class="container">
      <RouterLink class="navbar-brand fw-semibold" to="/">{{ nombreCaso }}</RouterLink>

      <ul class="navbar-nav me-auto flex-row flex-wrap gap-2">
        <li class="nav-item">
          <RouterLink class="nav-link" to="/catalogo">Catálogo</RouterLink>
        </li>
        <li class="nav-item">
          <RouterLink class="nav-link" to="/directorio">Directorio</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario">
          <RouterLink class="nav-link" to="/panel">Panel</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario?.rol === 'desarrollador'">
          <RouterLink class="nav-link" to="/mis-agentes">Mis Agentes</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario">
          <RouterLink class="nav-link" to="/ejecuciones">Ejecuciones</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario && sesion.usuario.rol !== 'admin'">
          <RouterLink class="nav-link" to="/programaciones">Programadas</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario && sesion.usuario.rol !== 'admin'">
          <RouterLink class="nav-link" to="/transferencias">Transferencias</RouterLink>
        </li>
        <li class="nav-item" v-if="sesion.usuario?.rol === 'admin'">
          <RouterLink class="nav-link text-warning" to="/admin">Admin</RouterLink>
        </li>
      </ul>

      <div v-if="sesion.usuario" class="d-flex align-items-center gap-2 text-white">
        <span v-if="sesion.usuario.rol !== 'admin'" class="badge text-bg-success">
          ${{ sesion.usuario.saldo_usd }} USD
        </span>
        <span class="small">{{ sesion.usuario.nombre }} ({{ sesion.usuario.rol }})</span>
        <button class="btn btn-outline-light btn-sm" @click="salir">Salir</button>
      </div>
      <div v-else class="d-flex gap-2">
        <RouterLink class="btn btn-outline-light btn-sm" to="/ingresar">Ingresar</RouterLink>
        <RouterLink class="btn btn-light btn-sm" to="/registro">Registrarse</RouterLink>
      </div>
    </div>
  </nav>

  <main class="container pb-5">
    <RouterView />
  </main>
</template>
