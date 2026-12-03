"""20 ejecuciones completas del fuente real contrastadas con Decimal."""
from decimal import Decimal, localcontext
from pathlib import Path
import unittest

from test_generacion import compilar_y_ejecutar, programa


# Entradas como texto para que la referencia no herede redondeo de float.
CASOS = [
    ('cero', '0', '0'),
    ('peso_cero', '0', '10'),
    ('longitud_cero', '100', '0'),
    ('una_unidad', '1', '1'),
    ('dos_unidades', '2', '2'),
    ('diez_unidades', '10', '10'),
    ('cien_unidades', '100', '100'),
    ('ejemplo_base', '1000', '50'),
    ('medias_unidades', '0.5', '0.5'),
    ('cuartos', '0.25', '0.25'),
    ('decimales', '123.456', '78.9'),
    ('dinosaurio_grande', '15000', '40'),
    ('dinosaurio_muy_grande', '100000', '120'),
    ('decimales_y_enteros', '2500.75', '35'),
    ('ambos_decimales', '1000.5', '50.5'),
    ('dato_pequeno', '0.001', '0.001'),
    ('limite_de_presentacion', '0.000001', '0.000001'),
    ('muchos_decimales', '12345.678901', '123.456789'),
    ('peso_muy_grande', '100000000', '500'),
    ('longitud_muy_grande', '2000', '1000000'),
]
RESULTADOS = []


class DinosaurioTests(unittest.TestCase):
    """Cada caso comprueba dos resultados y el orden de sus etiquetas."""


def crear_prueba(nombre, libras, pies):
    def prueba(self):
        salida = compilar_y_ejecutar(programa('1_dinosaurio.txt'),
                                    [libras, pies], salida_completa=True)
        import re
        valores = re.findall(r'\(OUT\): (\S+)', salida)
        self.assertEqual(len(valores), 2, salida)
        self.assertLess(salida.index('Ingrese el peso en libras:'),
                        salida.index('Ingrese la longitud en pies:'))
        self.assertLess(salida.index('Peso (kg):'), salida.index('Longitud (m):'))
        self.assertRegex(salida, r'Peso \(kg\):\s*Resultado del programa \(OUT\): ')
        self.assertRegex(salida, r'Longitud \(m\):\s*Resultado del programa \(OUT\): ')
        with localcontext() as contexto:
            contexto.prec = 40
            esperados = [Decimal(libras) * Decimal('0.45359237'),
                         Decimal(pies) * Decimal('0.3048')]
            errores = []
            for unidad, valor, esperado in zip(('kg', 'm'), valores, esperados):
                observado = Decimal(valor)
                self.assertTrue(observado.is_finite())
                diferencia = abs(observado - esperado)
                # La TM presenta seis decimales, no toda la precisión interna.
                self.assertLessEqual(diferencia, Decimal('0.0000005'),
                                     f'{nombre}: {unidad}: {valor} frente a {esperado}')
                errores.append(str(diferencia))
            RESULTADOS.append((nombre, libras, pies, *map(str, esperados),
                               *valores, *errores))
    return prueba


for indice, (nombre, libras, pies) in enumerate(CASOS, 1):
    setattr(DinosaurioTests, f'test_{indice:02d}_{nombre}',
            crear_prueba(nombre, libras, pies))


if __name__ == '__main__':
    resultado = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(DinosaurioTests))
    lineas = [
        'VALIDACIÓN DEL PROGRAMA DEL DINOSAURIO',
        'Fuente: Grupo 4/1_dinosaurio.txt',
        'Ruta: lexer -> parser -> semántico -> generación .tm -> tm.exe',
        'Referencia independiente: Decimal con precisión de 40 dígitos.',
        'kg = libras * 0.45359237; m = pies * 0.3048.',
        'Tolerancia absoluta: 0.0000005 por resultado (salida TM de seis decimales).',
        f'Casos ejecutados: {resultado.testsRun}; correctos: {len(RESULTADOS)}.',
        'Los datos son casos de validación; no se conocen los usados por la docente.',
        '',
    ]
    for i, (nombre, lb, ft, kg, m, out_kg, out_m, err_kg, err_m) in enumerate(RESULTADOS, 1):
        lineas.extend([
            f'{i:02d} {nombre}: entrada {lb} libras, {ft} pies',
            f'   Referencia exacta: {kg} kg; {m} m',
            f'   Salida TM:        {out_kg} kg; {out_m} m',
            f'   Error absoluto:   {err_kg} kg; {err_m} m; CORRECTO',
        ])
    lineas.extend(['', 'Resultado general: ' + ('APROBADO' if resultado.wasSuccessful() else 'FALLÓ')])
    ruta = Path(__file__).parent / 'docs' / 'resultados_20_pruebas_dinosaurio.txt'
    ruta.write_text('\n'.join(lineas) + '\n', encoding='utf-8')
    print(f'Reporte: {ruta}')
    raise SystemExit(not resultado.wasSuccessful())
