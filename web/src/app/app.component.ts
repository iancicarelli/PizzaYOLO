import { Component, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { RestauranteService } from './servicios/restaurante.service';

/** Marco común: barra con los roles y el estado de la conexión, visible en todas las pantallas. */
@Component({
  selector: 'app-raiz',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  template: `
    <nav class="navbar navbar-expand bg-dark" data-bs-theme="dark">
      <div class="container-fluid">
        <a class="navbar-brand" routerLink="/">Restaurante</a>
        <div class="navbar-nav me-auto">
          <a class="nav-link" routerLink="/garzon" routerLinkActive="active">Garzón</a>
          <a class="nav-link" routerLink="/cocina" routerLinkActive="active">Cocina</a>
          <a class="nav-link" routerLink="/caja" routerLinkActive="active">Caja</a>
        </div>
        <span id="estado-conexion" class="badge"
              [class.text-bg-success]="srv.conectado()" [class.text-bg-danger]="!srv.conectado()">
          {{ srv.conectado() ? 'Conectado' : 'Desconectado (reintentando…)' }}
        </span>
      </div>
    </nav>
    <main class="container-fluid py-3">
      <router-outlet />
    </main>
  `,
})
export class AppComponent {
  protected readonly srv = inject(RestauranteService);
}
