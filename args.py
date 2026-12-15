from random import random
import sys

SEED = int((2**32-1) * random())

AIRPLANE_COUNT = 5000

COMPARE = False
COMPARE_MAX_AIRPLANE_COUNT = 250

LAGR_COEFFICIENT = 2.0

DEBUG = False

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

def double(arg) -> None:
    match arg:
        case 'compare':
            global COMPARE, AIRPLANE_COUNT
            COMPARE = True
            AIRPLANE_COUNT = min(AIRPLANE_COUNT, COMPARE_MAX_AIRPLANE_COUNT)
        case 'debug':
            global DEBUG
            DEBUG = True
        case 'seed':
            double_value('seed', '0')

def double_value(arg, val) -> None:
    try:
        match arg:
            case 'coefficient':
                global LAGR_COEFFICIENT
                LAGR_COEFFICIENT = float(val)
            case 'sample-size':
                global AIRPLANE_COUNT
                AIRPLANE_COUNT = int(val)
            case 'seed':
                global SEED
                SEED = int(val)
    except Exception as e:
        print('Warning:', e)