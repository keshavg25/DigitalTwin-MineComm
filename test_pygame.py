import pygame
import sys

try:
    print('[1] pygame imported')
    pygame.init()
    print('[2] pygame initialized')
    
    # Try to create display
    screen = pygame.display.set_mode((400, 300))
    print('[3] display created - SUCCESS')
    print(f'[4] screen info: {screen}')
    
    pygame.quit()
    print('[5] pygame quit')
    
except Exception as e:
    print(f'[ERROR] {type(e).__name__}: {e}')
    sys.exit(1)
