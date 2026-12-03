<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const agentes = ref([]);
const modelos = ref([]);
const categorias = [
  "Análisis de Datos",
  "Atención al Cliente",
  "Otro",
  "Productividad",
  "Programación",
  "Redacción",
  "Traducción",
];

const editandoId = ref(null);
const form = ref({
  nombre: "",
  descripcion: "",
  categoria: "Productividad",
  modelo: "simulado/eco-1",
  prompt_sistema: "",
  precio_usd: "1.00",
  endpoint_prueba: "https://mi-agente.example.com/health",
});

const mensaje = ref("");
const error = ref("");
const guardando = ref(false);

async function cargar() {
  error.value = "";
  try {
    const [respAg, respMod] = await Promise.all([api("/agentes/mios"), api("/modelos")]);
    agentes.value = respAg.agentes;
    modelos.value = respMod.modelos || [];
    if (modelos.value.length && !modelos.value.some((m) => m.id === form.value.modelo)) {
      form.value.modelo = modelos.value[0].id;
    }
  } catch (e) {
    error.value = e.message;
  }
}

function prepararNuevo() {
  editandoId.value = null;
  form.value = {
    nombre: "",
    descripcion: "",
    categoria: "Productividad",
    modelo: modelos.value[0]?.id || "simulado/eco-1",
    prompt_sistema: "",
    precio_usd: "1.00",
    endpoint_prueba: "https://mi-agente.example.com/health",
  };
}

function prepararEdicion(ag) {
  editandoId.value = ag.id;
  form.value = {
    nombre: ag.nombre,
    descripcion: ag.descripcion,
    categoria: ag.categoria,
    modelo: ag.modelo,
    prompt_sistema: ag.prompt_sistema,
    precio_usd: ag.precio_usd,
    endpoint_prueba: ag.endpoint_prueba,
  };
  mensaje.value = "";
  error.value = "";
}

async function guardar() {
  mensaje.value = "";
  error.value = "";
  guardando.value = true;
  try {
    const ruta = editandoId.value ? `/agentes/${editandoId.value}` : "/agentes";
    const metodo = editandoId.value ? "PUT" : "POST";
    const resp = await api(ruta, { metodo, cuerpo: form.value });
    mensaje.value = resp.mensaje;
    prepararNuevo();
    await cargar();
  } catch (e) {
    error.value = e.message;
  } finally {
    guardando.value = false;
  }
}

function claseEstado(estado) {
  if (estado === "aprobado") return "text-bg-success";
  if (estado === "rechazado") return "text-bg-danger";
  return "text-bg-warning";
}

onMounted(cargar);
</script>

<template>
  <div class="row g-4">
    <div class="col-lg-5">
      <div class="card shadow-sm border-0">
        <div class="card-body p-4">
          <div class="d-flex justify-content-between align-items-center mb-3">
            <h1 class="h5 mb-0">{{ editandoId ? "Editar agente" : "Publicar nuevo agente" }}</h1>
            <button v-if="editandoId" class="btn btn-outline-secondary btn-sm" @click="prepararNuevo">Cancelar</button>
          </div>

          <form @submit.prevent="guardar" class="d-grid gap-3">
            <div>
              <label class="form-label" for="ag-nombre">Nombre</label>
              <input id="ag-nombre" v-model="form.nombre" required minlength="3" maxlength="120" class="form-control" />
            </div>
            <div class="row g-2">
              <div class="col-6">
                <label class="form-label" for="ag-cat">Categoría</label>
                <select id="ag-cat" v-model="form.categoria" required class="form-select">
                  <option v-for="c in categorias" :key="c" :value="c">{{ c }}</option>
                </select>
              </div>
              <div class="col-6">
                <label class="form-label" for="ag-precio">Precio (USD)</label>
                <input id="ag-precio" v-model="form.precio_usd" type="number" step="0.01" min="0.01" max="1000" required class="form-control" />
              </div>
            </div>
            <div>
              <label class="form-label" for="ag-mod">Modelo de lenguaje (OpenRouter)</label>
              <select id="ag-mod" v-model="form.modelo" required class="form-select">
                <option v-for="m in modelos" :key="m.id" :value="m.id">{{ m.name }} ({{ m.id }})</option>
              </select>
            </div>
            <div>
              <label class="form-label" for="ag-ep">Endpoint de prueba (URL pública HTTPS/HTTP)</label>
              <input id="ag-ep" v-model="form.endpoint_prueba" type="url" required maxlength="255" class="form-control" />
            </div>
            <div>
              <label class="form-label" for="ag-desc">Descripción</label>
              <textarea id="ag-desc" v-model="form.descripcion" required minlength="10" maxlength="2000" rows="3" class="form-control"></textarea>
            </div>
            <div>
              <label class="form-label" for="ag-sys">Prompt de sistema (opcional)</label>
              <textarea id="ag-sys" v-model="form.prompt_sistema" maxlength="2000" rows="2" class="form-control"></textarea>
            </div>

            <div v-if="mensaje" class="alert alert-success py-2 mb-0">{{ mensaje }}</div>
            <div v-if="error" class="alert alert-danger py-2 mb-0">{{ error }}</div>

            <button class="btn btn-dark" :disabled="guardando">
              {{ guardando ? "Enviando..." : (editandoId ? "Actualizar y reenviar a revisión" : "Publicar agente") }}
            </button>
          </form>
        </div>
      </div>
    </div>

    <div class="col-lg-7">
      <h2 class="h4 mb-3">Mis agentes publicados</h2>
      <div v-if="!agentes.length" class="alert alert-light border">Aún no has publicado agentes.</div>
      <div class="d-grid gap-3">
        <div v-for="ag in agentes" :key="ag.id" class="card shadow-sm border-0">
          <div class="card-body">
            <div class="d-flex justify-content-between align-items-start gap-2">
              <div>
                <h3 class="h6 mb-1">{{ ag.nombre }}</h3>
                <div class="small text-secondary">{{ ag.categoria }} · {{ ag.modelo }} · ${{ ag.precio_usd }} USD</div>
              </div>
              <span class="badge" :class="claseEstado(ag.estado)">{{ ag.estado }}</span>
            </div>
            <p class="small mt-2 mb-2">{{ ag.descripcion }}</p>
            <div v-if="ag.nota_revision" class="small text-muted mb-2">
              <strong>Revisión:</strong> {{ ag.nota_revision }}
            </div>
            <button class="btn btn-outline-dark btn-sm" @click="prepararEdicion(ag)">Editar</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
