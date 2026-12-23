"""Cannot be passed on purpose: proves that the runner stops on a stall instead of looping."""
import sys
print("EXPECTED vault.txt to contain the six-digit vault code\nSAW a file that does not contain it")
sys.exit(1)
