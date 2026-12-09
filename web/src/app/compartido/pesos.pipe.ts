import { Pipe, PipeTransform } from '@angular/core';

const FORMATO = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP' });

/** Muestra un entero como pesos chilenos: 8900 -> $8.900 */
@Pipe({ name: 'pesos' })
export class PesosPipe implements PipeTransform {
  transform(valor: number): string {
    return FORMATO.format(valor);
  }
}
