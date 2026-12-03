/****************************************************/
/* File: tm_kc.c                                    */
/* The TM ("Tiny Machine") computer                 */
/* Extension para el Compilador KC (UAA 2026):      */
/*  - registros y memoria de datos en double        */
/*  - LDC e IN aceptan numeros reales               */
/*  - instruccion TRNC r,s,t: reg(r) = trunc(reg(s))*/
/*  - opcion -g: ejecuta el programa al iniciar     */
/* Compiler Construction: Principles and Practice   */
/* Kenneth C. Louden                                */
/****************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <math.h>
#ifdef _WIN32
#include <windows.h>
#endif

#ifndef TRUE
#define TRUE 1
#endif
#ifndef FALSE
#define FALSE 0
#endif

/******* const *******/
#define   IADDR_SIZE  4096 /* increase for large programs */
#define   DADDR_SIZE  4096 /* increase for large programs */
#define   NO_REGS 8
#define   PC_REG  7

#define   LINESIZE  121
#define   WORDSIZE  20

/******* type  *******/

typedef enum {
   opclRR,     /* reg operands r,s,t */
   opclRM,     /* reg r, mem d+s */
   opclRA      /* reg r, int d+s */
   } OPCLASS;

typedef enum {
   /* RR instructions */
   opHALT,    /* RR     halt, operands are ignored */
   opIN,      /* RR     read into reg(r); s and t are ignored */
   opOUT,     /* RR     write from reg(r), s and t are ignored */
   opOUTC,    /* RR     imprimir un byte de texto desde reg(r) */
   opADD,    /* RR     reg(r) = reg(s)+reg(t) */
   opSUB,    /* RR     reg(r) = reg(s)-reg(t) */
   opMUL,    /* RR     reg(r) = reg(s)*reg(t) */
   opDIV,    /* RR     reg(r) = reg(s)/reg(t) */
   opTRNC,   /* RR     reg(r) = trunc(reg(s)), t se ignora (KC) */
   opRRLim,   /* limit of RR opcodes */

   /* RM instructions */
   opLD,      /* RM     reg(r) = mem(d+reg(s)) */
   opST,      /* RM     mem(d+reg(s)) = reg(r) */
   opRMLim,   /* Limit of RM opcodes */

   /* RA instructions */
   opLDA,     /* RA     reg(r) = d+reg(s) */
   opLDC,     /* RA     reg(r) = d ; reg(s) is ignored */
   opJLT,     /* RA     if reg(r)<0 then reg(7) = d+reg(s) */
   opJLE,     /* RA     if reg(r)<=0 then reg(7) = d+reg(s) */
   opJGT,     /* RA     if reg(r)>0 then reg(7) = d+reg(s) */
   opJGE,     /* RA     if reg(r)>=0 then reg(7) = d+reg(s) */
   opJEQ,     /* RA     if reg(r)==0 then reg(7) = d+reg(s) */
   opJNE,     /* RA     if reg(r)!=0 then reg(7) = d+reg(s) */
   opRALim    /* Limit of RA opcodes */
   } OPCODE;

typedef enum {
   srOKAY,
   srHALT,
   srIMEM_ERR,
   srDMEM_ERR,
   srZERODIVIDE
   } STEPRESULT;

typedef struct {
      int iop  ;
      int iarg1  ;
      int iarg2  ;
      int iarg3  ;
      double dval ;   /* constante real de LDC (KC) */
   } INSTRUCTION;

/******** vars ********/
int iloc = 0 ;
int dloc = 0 ;
int traceflag = FALSE;
int icountflag = FALSE;

INSTRUCTION iMem [IADDR_SIZE];
double dMem [DADDR_SIZE];
double reg [NO_REGS];

char * opCodeTab[]
        = {"HALT","IN","OUT","OUTC","ADD","SUB","MUL","DIV","TRNC","????",
            /* RR opcodes */
           "LD","ST","????", /* RM opcodes */
           "LDA","LDC","JLT","JLE","JGT","JGE","JEQ","JNE","????"
           /* RA opcodes */
          };

char * stepResultTab[]
        = {"Paso completado. El programa puede continuar con s o g.",
           "Ejecucion finalizada (HALT): el programa termino normalmente.",
           "Ejecucion detenida: se intento acceder fuera de la memoria de instrucciones.",
           "Ejecucion detenida: se intento acceder fuera de la memoria de datos.",
           "Ejecucion detenida: no se puede dividir entre cero. Revise el divisor del programa."
          };

char pgmName[1024];
FILE *pgm  ;

char in_Line[LINESIZE] ;
int lineLen ;
int inCol  ;
int num  ;
double numReal ;   /* valor real leido por getNum (KC) */
char word[WORDSIZE] ;
char ch  ;
int done  ;

/* Lectura segura desde consola (reemplaza gets, eliminada en C11). */
static int readConsoleLine(void)
{
  size_t len;
  int chExtra;
  if (!fgets(in_Line, sizeof(in_Line), stdin)) return FALSE;
  len = strcspn(in_Line, "\r\n");
  if (in_Line[len] == '\0' && len == sizeof(in_Line)-1)
  {
    while ((chExtra = getchar()) != '\n' && chExtra != EOF) {}
  }
  in_Line[len] = '\0';
  lineLen = (int)len;
  inCol = 0;
  return TRUE;
}

/* KC: imprime enteros sin decimales y reales sin ceros sobrantes */
static void formatearNumero(double v, char *buf, size_t tam)
{ size_t n;
  if (v == trunc(v) && fabs(v) < 1e15)
  { snprintf(buf, tam, "%.0f", v); return; }
  snprintf(buf, tam, "%.6f", v);
  n = strlen(buf);
  while (n > 0 && buf[n-1] == '0') buf[--n] = '\0';
  if (n > 0 && buf[n-1] == '.') buf[--n] = '\0';
}

/********************************************/
int opClass( int c )
{ if      ( c <= opRRLim) return ( opclRR );
  else if ( c <= opRMLim) return ( opclRM );
  else                    return ( opclRA );
} /* opClass */

/********************************************/
void writeInstruction ( int loc )
{ printf( "%5d: ", loc) ;
  if ( (loc >= 0) && (loc < IADDR_SIZE) )
  { printf("%6s%3d,", opCodeTab[iMem[loc].iop], iMem[loc].iarg1);
    switch ( opClass(iMem[loc].iop) )
    { case opclRR: printf("%1d,%1d", iMem[loc].iarg2, iMem[loc].iarg3);
                   break;
      case opclRM:
      case opclRA: if (iMem[loc].iop == opLDC)
                     printf("%g(%1d)", iMem[loc].dval, iMem[loc].iarg3);
                   else
                     printf("%3d(%1d)", iMem[loc].iarg2, iMem[loc].iarg3);
                   break;
    }
    printf ("\n") ;
  }
} /* writeInstruction */

/********************************************/
void getCh (void)
{ if (++inCol < lineLen)
  ch = in_Line[inCol] ;
  else ch = ' ' ;
} /* getCh */

/********************************************/
int nonBlank (void)
{ while ((inCol < lineLen)
         && (in_Line[inCol] == ' ') )
    inCol++ ;
  if (inCol < lineLen)
  { ch = in_Line[inCol] ;
    return TRUE ; }
  else
  { ch = ' ' ;
    return FALSE ; }
} /* nonBlank */

/********************************************/
int getNum (void)
{ int sign;
  double term, escala;
  int temp = FALSE;
  numReal = 0.0 ;
  do
  { sign = 1;
    while ( nonBlank() && ((ch == '+') || (ch == '-')) )
    { temp = FALSE ;
      if (ch == '-')  sign = - sign ;
      getCh();
    }
    term = 0.0 ;
    nonBlank();
    while (isdigit(ch))
    { temp = TRUE ;
      term = term * 10 + ( ch - '0' ) ;
      getCh();
    }
    if (ch == '.')               /* KC: parte decimal */
    { getCh();
      escala = 0.1;
      while (isdigit(ch))
      { temp = TRUE ;
        term = term + ( ch - '0' ) * escala ;
        escala = escala / 10 ;
        getCh();
      }
    }
    numReal = numReal + (term * sign) ;
  } while ( (nonBlank()) && ((ch == '+') || (ch == '-')) ) ;
  num = (int) numReal ;
  return temp;
} /* getNum */

/********************************************/
int getWord (void)
{ int temp = FALSE;
  int length = 0;
  if (nonBlank ())
  { while (isalnum(ch))
    { if (length < WORDSIZE-1) word [length++] =  ch ;
      getCh() ;
    }
    word[length] = '\0';
    temp = (length != 0);
  }
  return temp;
} /* getWord */

/********************************************/
int skipCh ( char c  )
{ int temp = FALSE;
  if ( nonBlank() && (ch == c) )
  { getCh();
    temp = TRUE;
  }
  return temp;
} /* skipCh */

/********************************************/
int atEOL(void)
{ return ( ! nonBlank ());
} /* atEOL */

/********************************************/
int error( char * msg, int lineNo, int instNo)
{ printf("Error al cargar el archivo TM, linea %d",lineNo);
  if (instNo >= 0) printf(" (instruccion %d)",instNo);
  printf("   %s\n",msg);
  return FALSE;
} /* error */

/********************************************/
int readInstructions (void)
{ OPCODE op;
  int arg1, arg2, arg3;
  double dval = 0.0;
  int loc, regNo, lineNo;
  for (regNo = 0 ; regNo < NO_REGS ; regNo++)
      reg[regNo] = 0 ;
  dMem[0] = DADDR_SIZE - 1 ;
  for (loc = 1 ; loc < DADDR_SIZE ; loc++)
      dMem[loc] = 0 ;
  for (loc = 0 ; loc < IADDR_SIZE ; loc++)
  { iMem[loc].iop = opHALT ;
    iMem[loc].iarg1 = 0 ;
    iMem[loc].iarg2 = 0 ;
    iMem[loc].iarg3 = 0 ;
  }
  lineNo = 0 ;
  while (fgets(in_Line, sizeof(in_Line), pgm) != NULL)
  {
    lineNo++;
    lineLen = (int)strcspn(in_Line, "\r\n");
    in_Line[lineLen] = '\0';
    inCol = 0;
    if ( (nonBlank()) && (in_Line[inCol] != '*') )
    { if (! getNum())
        return error("Bad location", lineNo,-1);
      loc = num;
      if (loc < 0 || loc >= IADDR_SIZE)
        return error("Location too large",lineNo,loc);
      if (! skipCh(':'))
        return error("Missing colon", lineNo,loc);
      if (! getWord ())
        return error("Missing opcode", lineNo,loc);
      op = opHALT ;
      while ((op < opRALim)
             && (strncmp(opCodeTab[op], word, 4) != 0) )
          op++ ;
      if (strncmp(opCodeTab[op], word, 4) != 0)
          return error("Illegal opcode", lineNo,loc);
      switch ( opClass(op) )
      { case opclRR :
        /***********************************/
        if ( (! getNum ()) || (num < 0) || (num >= NO_REGS) )
            return error("Bad first register", lineNo,loc);
        arg1 = num;
        if ( ! skipCh(','))
            return error("Missing comma", lineNo, loc);
        if ( (! getNum ()) || (num < 0) || (num >= NO_REGS) )
            return error("Bad second register", lineNo, loc);
        arg2 = num;
        if ( ! skipCh(',')) 
            return error("Missing comma", lineNo,loc);
        if ( (! getNum ()) || (num < 0) || (num >= NO_REGS) )
            return error("Bad third register", lineNo,loc);
        arg3 = num;
        dval = 0.0;
        break;

        case opclRM :
        case opclRA :
        /***********************************/
        if ( (! getNum ()) || (num < 0) || (num >= NO_REGS) )
            return error("Bad first register", lineNo,loc);
        arg1 = num;
        if ( ! skipCh(','))
            return error("Missing comma", lineNo,loc);
        if (! getNum ())
            return error("Bad displacement", lineNo,loc);
        arg2 = num;
        dval = numReal;
        if ( ! skipCh('(') && ! skipCh(',') )
            return error("Missing LParen", lineNo,loc);
        if ( (! getNum ()) || (num < 0) || (num >= NO_REGS))
            return error("Bad second register", lineNo,loc);
        arg3 = num;
        break;
        }
      iMem[loc].iop = op;
      iMem[loc].iarg1 = arg1;
      iMem[loc].iarg2 = arg2;
      iMem[loc].iarg3 = arg3;
      iMem[loc].dval  = dval;
    }
  }
  return TRUE;
} /* readInstructions */


/********************************************/
STEPRESULT stepTM (void)
{ INSTRUCTION currentinstruction  ;
  int pc  ;
  int r=0,s=0,t=0,m=0  ;
  int ok ;

  pc = (int) reg[PC_REG] ;
  if ( (pc < 0) || (pc >= IADDR_SIZE)  )
      return srIMEM_ERR ;
  reg[PC_REG] = pc + 1 ;
  currentinstruction = iMem[ pc ] ;
  switch (opClass(currentinstruction.iop) )
  { case opclRR :
    /***********************************/
      r = currentinstruction.iarg1 ;
      s = currentinstruction.iarg2 ;
      t = currentinstruction.iarg3 ;
      break;

    case opclRM :
    /***********************************/
      r = currentinstruction.iarg1 ;
      s = currentinstruction.iarg3 ;
      m = currentinstruction.iarg2 + (int) reg[s] ;
      if ( (m < 0) || (m >= DADDR_SIZE))
         return srDMEM_ERR ;
      break;

    case opclRA :
    /***********************************/
      r = currentinstruction.iarg1 ;
      s = currentinstruction.iarg3 ;
      m = currentinstruction.iarg2 + (int) reg[s] ;
      break;
  } /* case */

  switch ( currentinstruction.iop)
  { /* RR instructions */
    case opHALT :
    /***********************************/
      printf("\n[Fin del programa] Se alcanzo la instruccion HALT en la direccion %d.\n", pc);
      return srHALT ;
      /* break; */

    case opIN :
    /***********************************/
      do
      { printf("\n[Entrada del programa] El programa solicita un dato numerico (IN).\n");
        printf("Escriba un entero o decimal con punto y presione Enter: ");
        fflush(stdout);
        if (!readConsoleLine()) return srHALT;
        ok = getNum();
        if ( ! ok ) printf ("Entrada no valida. Intente con un numero, por ejemplo 12, -3 o 2.5.\n");
        else reg[r] = numReal;
      }
      while (! ok);
      break;

    case opOUT :  
      { char salida[64];
        formatearNumero(reg[r], salida, sizeof(salida));
        printf ("Resultado del programa (OUT): %s\n", salida ) ;
      }
      break;
    case opOUTC : putchar((unsigned char)(int)reg[r]); break;
    case opADD :  reg[r] = reg[s] + reg[t] ;  break;
    case opSUB :  reg[r] = reg[s] - reg[t] ;  break;
    case opMUL :  reg[r] = reg[s] * reg[t] ;  break;

    case opDIV :
    /***********************************/
      if ( reg[t] != 0 ) reg[r] = reg[s] / reg[t];
      else return srZERODIVIDE ;
      break;

    case opTRNC :  reg[r] = trunc(reg[s]) ;  break;   /* KC */

    /*************** RM instructions ********************/
    case opLD :    reg[r] = dMem[m] ;  break;
    case opST :    dMem[m] = reg[r] ;  break;

    /*************** RA instructions ********************/
    case opLDA :    reg[r] = m ; break;
    case opLDC :    reg[r] = currentinstruction.dval ;   break;
    case opJLT :    if ( reg[r] <  0 ) reg[PC_REG] = m ; break;
    case opJLE :    if ( reg[r] <=  0 ) reg[PC_REG] = m ; break;
    case opJGT :    if ( reg[r] >  0 ) reg[PC_REG] = m ; break;
    case opJGE :    if ( reg[r] >=  0 ) reg[PC_REG] = m ; break;
    case opJEQ :    if ( reg[r] == 0 ) reg[PC_REG] = m ; break;
    case opJNE :    if ( reg[r] != 0 ) reg[PC_REG] = m ; break;

    /* end of legal instructions */
  } /* case */
  return srOKAY ;
} /* stepTM */

/* Muestra el archivo .ci que genero el compilador TINY.
 * El simulador solamente interpreta .tm: NO crea codigo intermedio.
 * Se busca el archivo con mismo nombre base y en la misma carpeta. */
static void mostrarCodigoIntermedio(void)
{
  char ruta[sizeof(pgmName)];
  char *extension;
  char *base;
  FILE *archivo;
  char linea[512];
  size_t tam;

  if (snprintf(ruta, sizeof(ruta), "%s", pgmName) >= (int)sizeof(ruta))
  { puts("Ruta del programa demasiado larga."); return; }
  base = strrchr(ruta, '/');
  { char *winbase = strrchr(ruta, '\\');
    if (winbase && (!base || winbase > base)) base = winbase;
  }
  base = base ? base + 1 : ruta;
  extension = strrchr(base, '.');
  if (extension) *extension = '\0';
  tam = strlen(ruta);
  if (tam + strlen(".ci") >= sizeof(ruta))
  { puts("Ruta del programa demasiado larga."); return; }
  strcat(ruta, ".ci");
  archivo = fopen(ruta, "r");
  if (!archivo)
  {
    printf("\nNo se encontro el codigo intermedio: %s\n", ruta);
    puts("Genere los archivos .tm y .ci desde el Compilador KC.");
    puts("El comando v busca el .ci con el mismo nombre y carpeta que el .tm cargado.\n");
    return;
  }
  printf("\n======= CODIGO INTERMEDIO: %s =======\n", ruta);
  while (fgets(linea, sizeof(linea), archivo)) fputs(linea, stdout);
  fclose(archivo);
  puts("======= FIN DEL CODIGO INTERMEDIO =======\n");
}

/********************************************/
int doCommand (void)
{ char cmd;
  int stepcnt=0, i;
  int printcnt;
  int stepResult;
  int regNo, loc;
  do
  { printf ("Comando TM (h=ayuda): ");
    fflush(stdout);
    if (!readConsoleLine()) return FALSE;
  }
  while (! getWord ());

  cmd = word[0] ;
  switch ( cmd )
  { case 't' :
    /***********************************/
      traceflag = ! traceflag ;
      printf("Rastreo %s: %s\n", traceflag ? "activado" : "desactivado",
             traceflag ? "se mostrara cada instruccion antes de ejecutarla." : "solo se mostraran los mensajes y resultados.");
      break;

    case 'h' :
      puts("\nCOMANDOS DE LA MAQUINA TM:");
      puts(" h        Mostrar esta ayuda");
      puts(" v        Ver codigo intermedio (.ci) generado por el Compilador KC");
      puts(" i b n    Ver n instrucciones TM desde la direccion b");
      puts(" d b n    Ver n posiciones de memoria de datos desde b");
      puts(" r        Ver el contenido de los registros");
      puts(" s [n]    Ejecutar n instrucciones (por defecto 1)");
      puts(" g        Ejecutar el programa hasta HALT");
      puts(" t        Activar/desactivar rastreo de instrucciones");
      puts(" p        Activar/desactivar contador de instrucciones");
      puts(" c        Reiniciar registros y memoria de datos");
      puts(" q        Salir del simulador\n");
      puts("Ejemplos: s 5 ejecuta cinco instrucciones; d 0 10 muestra diez celdas desde 0.");
      puts("r muestra registros internos; R7 es el contador de programa (siguiente instruccion).");
      puts("IN solicita datos; OUT muestra resultados; HALT indica el fin del programa.");
      puts("El comando v muestra el archivo .ci del mismo programa.\n");
      break;

    case 'v' :
      mostrarCodigoIntermedio();
      break;

    case 'p' :
    /***********************************/
      icountflag = ! icountflag ;
      printf("Contador de instrucciones %s para el comando g.\n", icountflag ? "activado" : "desactivado");
      break;

    case 's' :
    /***********************************/
      if ( atEOL ())  stepcnt = 1;
      else if ( getNum ())  stepcnt = abs(num);
      else   printf("Cantidad no valida. Use s o s 5 para ejecutar uno o cinco pasos.\n");
      break;

    case 'g' :   stepcnt = 1 ;     break;

    case 'r' :
    /***********************************/
      puts("Registros internos de la TM (R7 indica la siguiente instruccion):");
      for (i = 0; i < NO_REGS; i++)
      { printf("%1d: %8g    ", i,reg[i]);
        if ( (i % 4) == 3 ) printf ("\n");
      }
      break;

    case 'i' :
    /***********************************/
      printcnt = 1 ;
      if ( getNum ())
      { iloc = num ;
        if ( getNum ()) printcnt = num ;
      }
      if ( ! atEOL ())
        printf ("Formato no valido. Use i 0 10 para ver diez instrucciones desde 0.\n");
      else
      { puts("Memoria de instrucciones: direccion, operacion y operandos.");
        while ((iloc >= 0) && (iloc < IADDR_SIZE)
                && (printcnt > 0) )
        { writeInstruction(iloc);
          iloc++ ;
          printcnt-- ;
        }
      }
      break;

    case 'd' :
    /***********************************/
      printcnt = 1 ;
      if ( getNum  ())
      { dloc = num ;
        if ( getNum ()) printcnt = num ;
      }
      if ( ! atEOL ())
        printf("Formato no valido. Use d 0 10 para ver diez celdas desde 0.\n");
      else
      { puts("Memoria de datos: direccion de la celda y valor almacenado.");
        while ((dloc >= 0) && (dloc < DADDR_SIZE)
                  && (printcnt > 0))
        { printf("%5d: %g\n",dloc,dMem[dloc]);
          dloc++;
          printcnt--;
        }
      }
      break;

    case 'c' :
    /***********************************/
      iloc = 0;
      dloc = 0;
      stepcnt = 0;
      for (regNo = 0;  regNo < NO_REGS ; regNo++)
            reg[regNo] = 0 ;
      dMem[0] = DADDR_SIZE - 1 ;
      for (loc = 1 ; loc < DADDR_SIZE ; loc++)
            dMem[loc] = 0 ;
      puts("Estado reiniciado: registros y datos restaurados. El programa sigue cargado; use g para ejecutarlo desde el inicio.");
      break;

    case 'q' : return FALSE;  /* break; */

    default : printf("Comando '%c' desconocido. Escriba h para consultar la ayuda.\n", cmd); break;
  }  /* case */
  stepResult = srOKAY;
  if ( stepcnt > 0 )
  { if ( cmd == 'g' )
    { stepcnt = 0;
      while (stepResult == srOKAY)
      { iloc = (int) reg[PC_REG] ;
        if ( traceflag ) writeInstruction( iloc ) ;
        stepResult = stepTM ();
        stepcnt++;
      }
      if ( icountflag )
        printf("Total de instrucciones ejecutadas por g: %d\n",stepcnt);
    }
    else
    { while ((stepcnt > 0) && (stepResult == srOKAY))
      { iloc = (int) reg[PC_REG] ;
        if ( traceflag ) writeInstruction( iloc ) ;
        stepResult = stepTM ();
        stepcnt-- ;
      }
    }
    printf( "%s\n",stepResultTab[stepResult] );
  }
  return TRUE;
} /* doCommand */


/********************************************/
/* E X E C U T I O N   B E G I N S   H E R E */
/********************************************/

int main( int argc, char * argv[] )
{ int autoEjecutar = (argc == 3 && strcmp(argv[2], "-g") == 0);
  /* Mostrar cada salida inmediatamente, también con tuberías del IDE. */
  setvbuf(stdout, NULL, _IONBF, 0);
#ifdef _WIN32
  SetConsoleOutputCP(CP_UTF8);
#endif
  if (argc != 2 && !autoEjecutar)
  { printf("Uso: %s archivo.tm [-g]\n",argv[0]);
    puts("Indique el archivo TM generado por el Compilador KC. -g inicia su ejecucion automaticamente.");
    exit(1);
  }
  if (snprintf(pgmName, sizeof(pgmName), "%s", argv[1]) >= (int)sizeof(pgmName))
  {
     fprintf(stderr, "Ruta del archivo demasiado larga.\n");
     return 1;
  }
  {
    const char *base = strrchr(pgmName, '/');
    const char *winbase = strrchr(pgmName, '\\');
    if (winbase && (!base || winbase > base)) base = winbase;
    base = base ? base + 1 : pgmName;
    if (strrchr(base, '.') == NULL)
    {
      if (strlen(pgmName)+4 >= sizeof(pgmName)) return 1;
      strcat(pgmName,".tm");
    }
  }
  pgm = fopen(pgmName,"r");
  if (pgm == NULL)
  { printf("No se pudo abrir el programa TM: '%s'. Revise la ruta y que el archivo exista.\n",pgmName);
    exit(1);
  }

  /* read the program */
  if ( ! readInstructions ())
  {
    fclose(pgm);
    return 1;
  }
  fclose(pgm);
  /* switch input file to terminal */
  /* reset( input ); */
  /* read-eval-print */
  printf("\n=== Maquina TM del Compilador KC ===\n");
  printf("Programa cargado: %s\n", pgmName);
  puts("IN pide un numero; OUT muestra un resultado; HALT significa que el programa termino.");
  puts("Los mensajes entre corchetes describen la ejecucion; no son resultados numericos del programa.");
  puts("Comandos: g = ejecutar, s = un paso, h = ayuda, q = salir.\n");
  if (autoEjecutar)          /* KC: ejecutar al iniciar */
  { STEPRESULT resultado = srOKAY;
    printf("Ejecutando %s ...\n", pgmName);
    while (resultado == srOKAY)
    { iloc = (int) reg[PC_REG] ;
      if ( traceflag ) writeInstruction( iloc ) ;
      resultado = stepTM ();
    }
    printf( "%s\n",stepResultTab[resultado] );
    printf("La consola sigue abierta para inspeccion: d 0 10 muestra memoria, r muestra registros y q sale.\n");
  }
  do
     done = ! doCommand ();
  while (! done );
  printf("Fin de la simulacion TM.\n");
  return 0;
}
