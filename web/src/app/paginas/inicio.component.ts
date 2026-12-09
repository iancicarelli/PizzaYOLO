import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';

/** Pantalla de inicio: elegir el rol. */
@Component({
  selector: 'app-inicio',
  imports: [RouterLink],
  template: `
    <h1 class="h3 mb-4">¿Qué pantalla vas a usar?</h1>
    <div class="row g-3">
      @for (rol of roles; track rol.ruta) {
        <div class="col-md-4">
          <a class="card h-100 text-decoration-none" [routerLink]="rol.ruta">
            <div class="card-body">
              <h2 class="h4 card-title">{{ rol.nombre }}</h2>
              <p class="card-text text-body-secondary">{{ rol.descripcion }}</p>
            </div>
          </a>
        </div>
      }
    </div>
  `,
})
export class InicioComponent {
  protected readonly roles = [
    { ruta: '/garzon', nombre: 'Garzón', descripcion: 'Tomar pedidos por mesa y recibir avisos de pedidos listos.' },
    { ruta: '/cocina', nombre: 'Cocina', descripcion: 'Ver los pedidos y avanzar su preparación.' },
    { ruta: '/caja', nombre: 'Caja', descripcion: 'Ver la cuenta de una mesa, cobrar y ver la boleta.' },
  ];
}
