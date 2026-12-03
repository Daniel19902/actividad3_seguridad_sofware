<script setup>
import { computed, onMounted, ref } from "vue";
import { api } from "@/api";

const roles = ref({});
const formulario = ref({
  nombre: "",
  email: "",
  password: "",
  rol: "",
  organizacion: "",
  descripcion_perfil: "",
  codigo_referido: "",
});
const mensaje = ref("");
const error = ref("");
const cargando = ref(false);

const rolesPublicos = computed(() =>
  Object.entries(roles.value)
    .filter(([, datos]) => datos.registro_publico)
    .map(([clave, datos]) => ({ clave, etiqueta: datos.etiqueta })),
);

onMounted(async () => {
  try {
    roles.value = (await api("/config")).roles;
    if (rolesPublicos.value.length) formulario.value.rol = rolesPublicos.value[0].clave;
  } catch (e) {
    error.value = e.message;
  }
});

async function registrar() {
  mensaje.value = "";
  error.value = "";
  cargando.value = true;
  try {
    const resp = await api("/auth/registro", { metodo: "POST", cuerpo: formulario.value });
    mensaje.value = resp.mensaje;
    formulario.value.password = "";
  } catch (e) {
    error.value = e.message;
  } finally {
    cargando.value = false;
  }
}
</script>

<template>
  <div class="row justify-content-center">
    <div class="col-md-7">
      <div class="card shadow-sm border-0">
        <div class="card-body p-4">
          <h1 class="h4 mb-2">Crear cuenta</h1>
          <p class="text-secondary small mb-3">
            Las cuentas nuevas quedan pendientes de aprobación. Si completas tu organización y una descripción
            de perfil (mínimo 15 caracteres), el bot de aprobación automática validará tu solicitud en el siguiente minuto.
          </p>

          <form @submit.prevent="registrar">
            <div class="row g-3">
              <div class="col-md-6">
                <label class="form-label" for="nombre">Nombre completo</label>
                <input id="nombre" v-model="formulario.nombre" required minlength="2" maxlength="120" class="form-control" />
              </div>
              <div class="col-md-6">
                <label class="form-label" for="rol">Tipo de cuenta</label>
                <select id="rol" v-model="formulario.rol" required class="form-select">
                  <option v-for="rol in rolesPublicos" :key="rol.clave" :value="rol.clave">
                    {{ rol.etiqueta }}
                  </option>
                </select>
              </div>
              <div class="col-md-6">
                <label class="form-label" for="email">Correo electrónico</label>
                <input id="email" v-model="formulario.email" type="email" required class="form-control" autocomplete="email" />
              </div>
              <div class="col-md-6">
                <label class="form-label" for="password">Contraseña (mín. 8 caracteres)</label>
                <input
                  id="password"
                  v-model="formulario.password"
                  type="password"
                  required
                  minlength="8"
                  class="form-control"
                  autocomplete="new-password"
                />
              </div>
              <div class="col-md-6">
                <label class="form-label" for="organizacion">Organización / Empresa</label>
                <input id="organizacion" v-model="formulario.organizacion" maxlength="120" class="form-control" placeholder="Ej. TechNova S.A." />
              </div>
              <div class="col-md-6">
                <label class="form-label" for="codigo_referido">Código de referido (opcional)</label>
                <input id="codigo_referido" v-model="formulario.codigo_referido" maxlength="32" class="form-control" placeholder="Ej. DEV1REF" />
              </div>
              <div class="col-12">
                <label class="form-label" for="descripcion">Descripción del perfil</label>
                <textarea
                  id="descripcion"
                  v-model="formulario.descripcion_perfil"
                  rows="3"
                  maxlength="1000"
                  class="form-control"
                  placeholder="Describe brevemente tu experiencia o caso de uso en el marketplace..."
                ></textarea>
              </div>
            </div>

            <div v-if="mensaje" class="alert alert-success py-2 mt-3">{{ mensaje }}</div>
            <div v-if="error" class="alert alert-danger py-2 mt-3">{{ error }}</div>

            <button class="btn btn-dark mt-3" :disabled="cargando">
              {{ cargando ? "Registrando..." : "Enviar solicitud de registro" }}
            </button>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>
