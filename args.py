from random import random
import sys

SEED = 0

AIRPLANE_COUNT_IS_DEFAULT = True
AIRPLANE_COUNT = 5000

COMPARE = False
COMPARE_DEF_AIRPLANE_COUNT = 50

LAGR_COEFFICIENT = 2.0

DEBUG = False

GATE_COUNT = 1.0

def __init__() -> None:
    for arg in sys.argv[1:]:
        if len(arg) > 2 and arg[0:2] == '--': 
            arg = arg[2:]
            arg_split = arg.split('=', 1)
            if len(arg_split) == 1:
                double(arg)
            else:
                arg, val = arg_split[0], arg_split[1]
                double_value(arg, val)
        elif len(arg) >= 2 and arg[0] == '-' and arg[1] != '-':
            args = arg[1:]
            for arg in args:
                single(arg)

def single(arg) -> None:
    match arg:
        case 'c':double('compare')
        case 'D':double('debug')
        case 's':double('seed') 
        case _: print(f'Warning: unknown flag -{arg}')

def double(arg) -> None:
    match arg:
        case 'compare':
            global COMPARE, AIRPLANE_COUNT, COMPARE_DEF_AIRPLANE_COUNT, AIRPLANE_COUNT_IS_DEFAULT
            COMPARE = True
            if AIRPLANE_COUNT_IS_DEFAULT:
                AIRPLANE_COUNT = COMPARE_DEF_AIRPLANE_COUNT
        case 'debug':
            global DEBUG
            DEBUG = True
        case 'seed': double_value('seed', str(int((2**32-1) * random())))
        case _: print(f'Warning: unknown flag --{arg}')

def double_value(arg, val) -> None:
    try:
        match arg:
            case 'coefficient':
                global LAGR_COEFFICIENT
                LAGR_COEFFICIENT = float(val)
            case 'gate-count':
                global GATE_COUNT
                count = float(val)
                if not 0 < count:
                    raise ValueError('--gate-count must be above 0')
                GATE_COUNT = count
            case 'sample-size':
                global AIRPLANE_COUNT, AIRPLANE_COUNT_IS_DEFAULT
                AIRPLANE_COUNT_IS_DEFAULT = False
                AIRPLANE_COUNT = int(val)
            case 'seed':
                global SEED
                SEED = int(val)
            case _: print(f'Warning: unknown flag --{arg}')
    except Exception as e:
        print('Warning:', e)