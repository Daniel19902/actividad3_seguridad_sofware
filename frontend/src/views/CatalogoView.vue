<script setup>
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api } from "@/api";
import { sesion } from "@/sesion";

const router = useRouter();
const agentes = ref([]);
const categorias = ref([]);
const q = ref("");
const categoria = ref("");
const error = ref("");
const cargando = ref(false);

async function cargarCatalogo() {
  error.value = "";
  cargando.value = true;
  try {
    const params = new URLSearchParams();
    if (q.value.trim()) params.set("q", q.value.trim());
    if (categoria.value) params.set("categoria", categoria.value);
    const qs = params.toString() ? `?${params.toString()}` : "";
    const resp = await api(`/agentes${qs}`);
    agentes.value = resp.agentes;
    categorias.value = resp.categorias;
  } catch (e) {
    error.value = e.message;
  } finally {
    cargando.value = false;
  }
}

function irAEjecutar(agenteId) {
  if (!sesion.usuario) {
    router.push({ name: "ingresar" });
    return;
  }
  router.push({ name: "ejecuciones", query: { agente: String(agenteId) } });
}

onMounted(cargarCatalogo);
</script>

<template>
  <div>
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
      <h1 class="h3 mb-0">Catálogo de Agentes IA</h1>
      <RouterLink v-if="sesion.usuario?.rol === 'desarrollador'" class="btn btn-dark btn-sm" to="/mis-agentes">
        + Publicar agente
      </RouterLink>
    </div>

    <form class="row g-2 mb-4" @submit.prevent="cargarCatalogo">
      <div class="col-md-6">
        <input v-model="q" class="form-control" placeholder="Buscar por nombre o descripción..." maxlength="100" />
      </div>
      <div class="col-md-4">
        <select v-model="categoria" class="form-select" @change="cargarCatalogo">
          <option value="">Todas las categorías</option>
          <option v-for="cat in categorias" :key="cat" :value="cat">{{ cat }}</option>
        </select>
      </div>
      <div class="col-md-2">
        <button class="btn btn-dark w-100" :disabled="cargando">Filtrar</button>
      </div>
    </form>

    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
    <div v-if="!cargando && !agentes.length" class="alert alert-light border">
      No hay agentes aprobados que coincidan con la búsqueda.
    </div>

    <div class="row g-3">
      <div v-for="ag in agentes" :key="ag.id" class="col-md-6 col-lg-4">
        <div class="card h-100 shadow-sm border-0">
          <div class="card-body d-flex flex-column">
            <div class="d-flex justify-content-between align-items-start gap-2 mb-2">
              <h2 class="h5 mb-0">{{ ag.nombre }}</h2>
              <span class="badge text-bg-success">${{ ag.precio_usd }} USD</span>
            </div>
            <div class="mb-2 d-flex flex-wrap gap-1">
              <span class="badge text-bg-secondary">{{ ag.categoria }}</span>
              <span class="badge text-bg-light border text-dark">{{ ag.modelo }}</span>
            </div>
            <p class="small text-secondary flex-grow-1">{{ ag.descripcion }}</p>
            <div class="small text-muted mb-3">
              <div><strong>Autor:</strong> {{ ag.desarrollador_nombre }}</div>
              <div class="text-truncate"><strong>Endpoint ref.:</strong> <code>{{ ag.endpoint_prueba }}</code></div>
            </div>
            <button class="btn btn-dark btn-sm w-100" @click="irAEjecutar(ag.id)">
              Ejecutar con API Key
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
