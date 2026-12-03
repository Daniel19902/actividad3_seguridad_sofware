<script setup>
import { sesion } from "@/sesion";
</script>

<template>
  <div class="row g-4">
    <div class="col-lg-8">
      <div class="card shadow-sm border-0">
        <div class="card-body p-4">
          <h1 class="h3 mb-3">AI Agent Marketplace</h1>
          <p class="text-secondary">
            Plataforma donde desarrolladores publican agentes de inteligencia artificial especializados
            y empresas los descubren, ejecutan mediante API key, programan de forma recurrente o condicional
            y gestionan su saldo en USD.
          </p>

          <div class="d-flex flex-wrap gap-2 mt-3">
            <RouterLink class="btn btn-dark" to="/catalogo">Explorar catálogo de agentes</RouterLink>
            <RouterLink v-if="!sesion.usuario" class="btn btn-outline-dark" to="/registro">Crear cuenta</RouterLink>
            <RouterLink v-if="sesion.usuario" class="btn btn-outline-dark" to="/panel">Ir a mi panel</RouterLink>
            <RouterLink v-if="sesion.usuario?.rol === 'admin'" class="btn btn-warning" to="/admin">
              Panel de administración
            </RouterLink>
          </div>
        </div>
      </div>
    </div>

    <div class="col-lg-4">
      <div class="card shadow-sm border-0">
        <div class="card-body">
          <h2 class="h6 text-uppercase text-secondary mb-3">Módulos activos</h2>
          <ul class="list-unstyled mb-0 small d-grid gap-2">
            <li><strong>Registro y verificación:</strong> aprobación manual + bot C++ (cada 60 s), API keys y referidos ($5 USD).</li>
            <li><strong>Catálogo de agentes:</strong> publicación por desarrolladores y moderación administrativa.</li>
            <li><strong>Ejecución vía API Key:</strong> cobro atómico e integración con OpenRouter (simulado).</li>
            <li><strong>Ejecuciones programadas:</strong> disparo recurrente o condicional por robot C++ (cada 1 s).</li>
            <li><strong>Transferencias:</strong> envío de saldo en USD entre cuentas activas con libro contable.</li>
          </ul>
        </div>
      </div>
    </div>
  </div>
</template>
