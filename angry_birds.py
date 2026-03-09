"""
Angry Birds - Python Clone
A physics-based puzzle game built with pygame and pymunk.
Project by Shaun, Paulina, Sebastian & Johannes.
"""

import pygame
import pymunk
import math
import sys
import random
import os

# ── paths ──────────────────────────────────────────────────────────────────────
ASSETS = "/Users/stokesshaun126/PycharmProjects/ProgrammingProject/assets/game_assets"

# ── constants ──────────────────────────────────────────────────────────────────
W, H      = 1100, 650
FPS       = 60
GRAVITY   = 1200
GROUND_Y  = 535   # pygame y of ground surface

SLING_X      = 155
SLING_FORK_Y = GROUND_Y - 148
SLING_REST_Y = GROUND_Y - 120

# colours (fallback / UI)
WHITE     = (255, 255, 255)
GREY      = (180, 180, 180)
DARK_GREY = ( 60,  60,  60)
ORANGE    = (255, 140,   0)
RED_DMG   = (255,  50,  50)
WOOD_COL  = (180, 130,  60)
STONE_COL = (150, 150, 160)
ICE_COL   = (180, 220, 250)
PIG_COL   = ( 80, 180,  80)
BLACK_COL = ( 30,  30,  30)


def v2(pos):
    """
    Safely convert a pymunk position (which may contain NaN or float values)
    into a tuple of plain integers suitable for pygame drawing calls.
    Returns (0, 0) if conversion fails or values are not a number.
    """
    try:
        x, y = float(pos[0]), float(pos[1])
        if math.isnan(x) or math.isnan(y): return (0, 0)
        return int(x), int(y)
    except: return (0, 0)


def dist(a, b):
    """
    Calculate the Euclidean distance between two 2D points a and b.
    Used for collision proximity checks between birds, pigs, and blocks.
    """
    return math.hypot(a[0]-b[0], a[1]-b[1])


# ── asset loader ───────────────────────────────────────────────────────────────
_cache = {}
def load(name, w=None, h=None):
    """
    Load a PNG image from the assets folder and optionally resize it.
    Results are cached so each unique (name, width, height) combination
    is only loaded from disk once, improving performance.
    """
    key = (name, w, h)
    if key not in _cache:
        path = os.path.join(ASSETS, name)
        img  = pygame.image.load(path).convert_alpha()
        if w and h:
            img = pygame.transform.smoothscale(img, (w, h))
        _cache[key] = img
    return _cache[key]


# ── direct damage check ────────────────────────────────────────────────────────
PIG_HIT_DMG   = 65   # base pig damage per direct bird hit
BLOCK_HIT_DMG = 45   # base block damage per direct bird hit

def check_hits(birds, pigs, blocks, bird_vels=False):
    """
    Check whether any launched bird is currently overlapping a pig or block.
    Uses simple distance-based proximity rather than pymunk collision callbacks
    for reliability across pymunk versions.

    Only registers a hit if the bird is moving faster than a minimum speed (40),
    preventing slow rolling contacts from counting as hits.

    Returns a list of (object, damage, bird_velocity) tuples for each hit found.
    The bird_velocity is passed through so pigs can receive directional impulses.
    """
    results = []
    for bird in birds:
        if not bird.launched or bird.dead: continue
        bx, by = bird.body.position
        spd    = bird.body.velocity.length
        if spd < 40: continue
        br  = bird.RADIUS
        bvx, bvy = bird.body.velocity
        for pig in pigs:
            if pig.dead: continue
            if dist((bx,by), v2(pig.body.position)) < br + pig.RADIUS + 4:
                results.append((pig, PIG_HIT_DMG * bird.DMG_MULT, (bvx,bvy)))
        for blk in blocks:
            if blk.dead: continue
            if dist((bx,by), v2(blk.body.position)) < br + max(blk.w,blk.h)*0.55:
                results.append((blk, BLOCK_HIT_DMG * bird.DMG_MULT, (bvx,bvy)))
    return results


# ── Birds ──────────────────────────────────────────────────────────────────────
class Bird:
    """
    Base class for all bird types. Handles physics body creation, launching,
    trail rendering, and removal from the pymunk space.

    Class attributes define the bird's size, mass, damage multiplier,
    sprite image, and display colour. Subclasses override these to create
    different bird types with unique stats and abilities.
    """
    RADIUS   = 32
    MASS     = 4
    DMG_MULT = 1.6   # multiplier applied to base PIG_HIT_DMG on contact
    IMG      = "bird_red.png"
    colour   = (220, 50, 50)

    def __init__(self, space, pos):
        """
        Create a bird at the given position inside the given pymunk Space.
        Sets up the circular physics body and shape, adds them to the space,
        and initialises launch/trail/ability state flags.
        """
        self.space        = space
        self.launched     = False
        self.dead         = False
        self.ability_used = False
        self.trail        = []
        m = pymunk.moment_for_circle(self.MASS, 0, self.RADIUS)
        self.body  = pymunk.Body(self.MASS, m)
        self.body.position = pos
        self.shape = pymunk.Circle(self.body, self.RADIUS)
        self.shape.elasticity     = 0.25
        self.shape.friction       = 0.8
        self.shape.collision_type = 2
        self.shape.bird           = self
        space.add(self.body, self.shape)
        self._img = None

    def _get_img(self, r):
        """
        Return the bird's sprite image scaled to fit its current radius.
        Delegates to the cached load() function.
        """
        d = r * 2
        return load(self.IMG, d, d)

    def freeze(self, pos):
        """
        Lock the bird at the given position by zeroing all physics state.
        Called every frame while the bird is sitting on the slingshot so
        that gravity and collisions cannot move it before launch.
        """
        self.body.position          = pos
        self.body.velocity          = (0, 0)
        self.body.angular_velocity  = 0
        self.body.force             = (0, 0)
        self.body.torque            = 0

    def launch(self, vx, vy):
        """
        Fire the bird by setting its launched flag and applying an initial
        velocity (vx, vy) calculated from the slingshot drag distance.
        """
        self.launched         = True
        self.body.velocity    = (vx, vy)

    def use_ability(self):
        """
        Trigger the bird's special ability. Base Bird (red) has no ability
        so this returns an empty list. Subclasses override this method to
        implement splitting, speed boost, or explosion.
        """
        return []

    def update(self):
        """
        Called once per frame. Appends the current position to the trail
        list for drawing the dotted path, trims the trail to 25 entries,
        and marks the bird as dead if it flies out of the world bounds.
        Also counts down the dead_timer if the bird has been pushed aside
        after the next bird loads, removing it after 1.5 seconds.
        """
        pos = v2(self.body.position)
        if self.launched and pos != (0,0):
            self.trail.append(pos)
            if len(self.trail) > 25: self.trail.pop(0)
        x, y = self.body.position
        if x < -300 or x > W+300 or y > H+300: self.dead = True
        if hasattr(self, "dead_timer"):
            self.dead_timer += 1
            if self.dead_timer > 90: self.dead = True

    def draw(self, surf):
        """
        Draw the bird's motion trail as fading semi-transparent circles,
        then draw the rotated sprite image centred on the physics body position.
        """
        for i, t in enumerate(self.trail):
            r = max(2, int(self.RADIUS * 0.5 * i / max(len(self.trail),1)))
            a = int(150 * i / max(len(self.trail),1))
            s = pygame.Surface((r*2+1,r*2+1), pygame.SRCALPHA)
            pygame.draw.circle(s, (*self.colour, a), (r,r), r)
            surf.blit(s, (t[0]-r, t[1]-r))
        pos  = v2(self.body.position)
        ang  = -math.degrees(self.body.angle)
        img  = self._get_img(self.RADIUS)
        rot  = pygame.transform.rotate(img, ang)
        rect = rot.get_rect(center=pos)
        surf.blit(rot, rect)

    def remove(self):
        """
        Safely remove the bird's body and shape from the pymunk space.
        Silently ignores errors in case the object was already removed.
        """
        try: self.space.remove(self.body, self.shape)
        except: pass


class BlueBird(Bird):
    """
    Blue bird — splits into three birds on ability activation.
    Lighter and smaller than red, with a slightly lower damage multiplier.
    Ability: Press SPACE to split into three birds flying in a spread pattern.
    """
    RADIUS=24; MASS=2; DMG_MULT=1.68; IMG="bird_blue.png"; colour=(70,130,220)

    def use_ability(self):
        """
        Split this bird into three BlueBirds flying at -20, 0, and +20 degree
        angles relative to the current velocity. The original bird is marked
        dead and replaced by the three new ones in the active bird list.
        """
        if self.ability_used or not self.launched: return []
        self.ability_used = True
        vx, vy = self.body.velocity
        out = []
        for ang in [-20, 0, 20]:
            r=math.radians(ang); ca,sa=math.cos(r),math.sin(r)
            b=BlueBird(self.space, self.body.position)
            b.launched=True; b._on_sling=False; b.ability_used=True
            b.body.velocity=(vx*ca-vy*sa, vx*sa+vy*ca)
            out.append(b)
        self.dead=True; return out


class YellowBird(Bird):
    """
    Yellow bird — boosts to nearly 4x speed on ability activation.
    Same size and mass as the red bird but higher damage multiplier.
    Ability: Press SPACE to instantly triple the bird's current speed.
    """
    RADIUS=32; MASS=4; DMG_MULT=2.16; IMG="bird_yellow.png"; colour=(240,200,30)

    def use_ability(self):
        """
        Multiply the bird's velocity by 3.8 in its current direction of travel,
        creating a powerful speed-boost that increases both impact force and range.
        Can only be activated once per launch.
        """
        if self.ability_used or not self.launched: return []
        self.ability_used=True
        vx,vy=self.body.velocity; sp=math.hypot(vx,vy)
        if sp>0: self.body.velocity=(vx/sp*sp*3.8, vy/sp*sp*3.8)
        return []


class BlackBird(Bird):
    """
    Black bird — triggers a large explosion on ability activation.
    Heaviest bird with the biggest radius. Direct hit damage is moderate
    but the explosion deals heavy area damage and pushes objects outward.
    Ability: Press SPACE to explode, damaging all objects within radius 180.
    """
    RADIUS=36; MASS=9; DMG_MULT=1.5; IMG="bird_black.png"; colour=(30,30,30)

    def use_ability(self):
        """
        Signal the Game object to trigger an explosion centred on this bird.
        Returns the string "EXPLODE" which the Game._use_ability() method
        intercepts to call Game._explode(). Can only be used once per launch.
        """
        if self.ability_used or not self.launched: return []
        self.ability_used=True; return "EXPLODE"


# ── Pig ────────────────────────────────────────────────────────────────────────
class Pig:
    """
    Enemy target. Starts as a static (immovable) physics body so it stays
    in place on top of structures. On first hit it converts to a dynamic body
    and receives directional impulse so it flies in the direction of the impact.
    Displays a health bar and flashes red when damaged.
    """
    RADIUS = 34
    MAX_HP = 120

    def __init__(self, space, x, y):
        """
        Create a pig at pixel position (x, y) as a static circular body.
        Static means gravity and collisions won't move it until it is hit.
        """
        self.space=space; self.hp=self.MAX_HP; self.dead=False; self._flash=0
        self.body=pymunk.Body(body_type=pymunk.Body.STATIC)
        self.body.position=(x,y)
        self.shape=pymunk.Circle(self.body,self.RADIUS)
        self.shape.elasticity=0.15; self.shape.friction=1.8
        self.shape.collision_type=3; self.shape.pig=self
        space.add(self.body,self.shape)
        self._img=None

    def take_damage(self, d, impulse_vel=None):
        """
        Reduce the pig's HP by d. On the first hit, convert the body from
        static to dynamic so physics applies, then apply an impulse in the
        direction of impulse_vel (the bird's velocity) so the pig reacts
        realistically to the impact. Marks the pig as dead when HP reaches 0.
        """
        if self.body.body_type == pymunk.Body.STATIC:
            self.space.remove(self.body, self.shape)
            m = pymunk.moment_for_circle(4, 0, self.RADIUS)
            new_body = pymunk.Body(4, m)
            new_body.position = self.body.position
            self.shape = pymunk.Circle(new_body, self.RADIUS)
            self.shape.elasticity = 0.3
            self.shape.friction = 1.2
            self.shape.collision_type = 3
            self.shape.pig = self
            self.body = new_body
            self.space.add(self.body, self.shape)
            if impulse_vel:
                ivx, ivy = impulse_vel
                speed = math.hypot(ivx, ivy)
                if speed > 0:
                    scale = min(speed * 0.12, 180)
                    self.body.apply_impulse_at_local_point(
                        (ivx/speed*scale, ivy/speed*scale), (0,0))
        self.hp -= d; self._flash = 8
        if self.hp <= 0: self.hp = 0; self.dead = True

    def update(self):
        """
        Called once per frame. Marks the pig as dead if it travels outside
        the allowed world boundaries, ensuring the level can end even if a
        pig is sent flying off screen by an explosion or collision.
        """
        x, y = self.body.position
        if x < -200 or x > W+200 or y > H+200 or y < -H*2:
            self.dead = True

    def draw(self, surf):
        """
        Draw the pig sprite rotated to match its physics body angle.
        Overlays a red tint for a few frames after taking damage.
        Draws a green/red HP bar above the pig showing remaining health.
        """
        pos=v2(self.body.position)
        ang=-math.degrees(self.body.angle)
        d=self.RADIUS*2
        img=load("pig.png",d,d)
        if self._flash>0:
            img=img.copy()
            red=pygame.Surface(img.get_size(),pygame.SRCALPHA)
            red.fill((255,0,0,120))
            img.blit(red,(0,0),special_flags=pygame.BLEND_RGBA_MULT)
            self._flash-=1
        rot=pygame.transform.rotate(img,ang)
        rect=rot.get_rect(center=pos)
        surf.blit(rot,rect)
        pct=self.hp/self.MAX_HP
        bw=self.RADIUS*2; bx=pos[0]-self.RADIUS; by=pos[1]-self.RADIUS-10
        pygame.draw.rect(surf,(80,0,0),(bx,by,bw,6))
        pygame.draw.rect(surf,(0,200,0),(bx,by,int(bw*pct),6))
        pygame.draw.rect(surf,WHITE,(bx,by,bw,6),1)

    def remove(self):
        """
        Safely remove the pig's body and shape from the pymunk space.
        Silently ignores errors in case the object was already removed.
        """
        try: self.space.remove(self.body,self.shape)
        except: pass


# ── Block ──────────────────────────────────────────────────────────────────────
class Block:
    """
    A rectangular building block used to construct level structures.
    Supports three materials — wood, stone, and ice — each with different
    HP and colour. Like pigs, blocks start static and become dynamic physics
    bodies when first hit, causing the structure to collapse naturally.
    """

    def __init__(self, space, x, y, w, h, mat="wood"):
        """
        Create a block with its top-left corner at (x, y), with dimensions
        w × h pixels and the given material. The block is added to the pymunk
        space as a static body so it won't move until struck.
        """
        self.space=space; self.mat=mat; self.dead=False
        self.w,self.h=w,h; self._flash=0
        if mat=="wood":   self.MAX_HP=100; self.colour=WOOD_COL
        elif mat=="stone":self.MAX_HP=280; self.colour=STONE_COL
        else:             self.MAX_HP=55;  self.colour=ICE_COL
        self.hp=self.MAX_HP
        cx,cy=x+w/2,y+h/2
        self.body=pymunk.Body(body_type=pymunk.Body.STATIC)
        self.body.position=(cx,cy)
        self.shape=pymunk.Poly.create_box(self.body,(w,h))
        self.shape.elasticity=0.05; self.shape.friction=1.5
        self.shape.collision_type=4; self.shape.block=self
        space.add(self.body,self.shape)

    def take_damage(self, d):
        """
        Reduce the block's HP by d. On the first hit, convert from static
        to a dynamic physics body so it tumbles under gravity and collisions.
        Draws crack lines once HP falls below 65% to show visible damage.
        Marks block as dead when HP reaches 0.
        """
        if self.body.body_type == pymunk.Body.STATIC:
            self.space.remove(self.body, self.shape)
            mass = max(1.0, self.w*self.h/1800)
            mom = pymunk.moment_for_box(mass,(self.w,self.h))
            new_body = pymunk.Body(mass, mom)
            new_body.position = self.body.position
            new_body.angle = self.body.angle
            self.shape = pymunk.Poly.create_box(new_body,(self.w,self.h))
            self.shape.elasticity=0.03; self.shape.friction=2.0
            self.shape.collision_type=4; self.shape.block=self
            self.body = new_body
            self.space.add(self.body, self.shape)
        self.hp-=d; self._flash=5
        if self.hp<=0: self.hp=0; self.dead=True

    def draw(self, surf):
        """
        Draw the block as a filled rotated polygon using its physics vertices.
        Flashes red briefly after taking damage. Draws crack lines when
        health is below 65%. Shows a small HP bar above the block.
        """
        pts=[v2(self.body.local_to_world(v)) for v in self.shape.get_vertices()]
        col=RED_DMG if self._flash>0 else self.colour
        if self._flash>0: self._flash-=1
        pygame.draw.polygon(surf,col,pts)
        pygame.draw.polygon(surf,(30,30,30),pts,2)
        pct=self.hp/self.MAX_HP
        if pct<0.65:
            cx=sum(p[0] for p in pts)//4; cy=sum(p[1] for p in pts)//4
            pygame.draw.line(surf,(60,30,0),(cx,cy),(cx+9,cy-11),1)
            pygame.draw.line(surf,(60,30,0),(cx,cy),(cx-7,cy+9),1)
        bw=min(self.w,40); bx=pts[0][0]; by=min(p[1] for p in pts)-7
        pygame.draw.rect(surf,(80,0,0),(bx,by,bw,4))
        pygame.draw.rect(surf,(200,150,0),(bx,by,int(bw*pct),4))

    def remove(self):
        """
        Safely remove the block's body and shape from the pymunk space.
        Silently ignores errors in case the object was already removed.
        """
        try: self.space.remove(self.body,self.shape)
        except: pass


# ── Particle ───────────────────────────────────────────────────────────────────
class Particle:
    """
    A short-lived visual particle used for destruction and explosion effects.
    Spawned in bursts when birds, pigs, or blocks are destroyed.
    Moves outward with random velocity, falls under simulated gravity,
    and fades out over its lifetime.
    """

    def __init__(self, x, y, col):
        """
        Spawn a particle at (x, y) with the given colour. Assigns a random
        outward direction and speed, and a random lifetime and radius.
        """
        self.x,self.y=float(x),float(y)
        a=random.uniform(0,2*math.pi); s=random.uniform(3,12)
        self.vx,self.vy=math.cos(a)*s,math.sin(a)*s
        self.life=random.randint(18,45); self.col=col; self.r=random.randint(3,8)

    def update(self):
        """
        Advance the particle by one frame: move by velocity, apply
        downward gravity to vy, and decrement the remaining lifetime.
        """
        self.x+=self.vx; self.y+=self.vy; self.vy+=0.55; self.life-=1

    def draw(self, surf):
        """
        Draw the particle as a filled circle that fades out as its
        lifetime decreases, using an SRCALPHA surface for transparency.
        """
        s=pygame.Surface((self.r*2,self.r*2),pygame.SRCALPHA)
        a=max(0,int(255*self.life/45))
        pygame.draw.circle(s,(*self.col,a),(self.r,self.r),self.r)
        surf.blit(s,(int(self.x)-self.r,int(self.y)-self.r))


# ── HitMark ───────────────────────────────────────────────────────────────────
class HitMark:
    """
    A floating damage number that appears above a pig or block when it is hit.
    Rises upward and fades out over ~50 frames. Shows a starburst flash
    effect for the first few frames to draw the player's attention.
    """

    def __init__(self, x, y, dmg):
        """
        Create a hit marker at (x, y) showing the given damage value.
        Starts moving upward at -2.5 pixels per frame.
        """
        self.x, self.y = float(x), float(y)
        self.dmg  = int(dmg)
        self.life = 50
        self.vy   = -2.5

    def update(self):
        """
        Move the marker upward each frame, slowing down gradually,
        and decrement its lifetime counter.
        """
        self.y  += self.vy
        self.vy *= 0.92
        self.life -= 1

    def draw(self, surf, font):
        """
        Draw the damage number with a dark outline for readability,
        fading out as lifetime decreases. Renders a starburst of short
        yellow lines radiating outward for the first 15 frames.
        """
        alpha = max(0, int(255 * self.life / 50))
        scale = 1.0 + (1.0 - self.life/50) * 0.6
        size  = max(14, int(22 * scale))
        f = pygame.font.SysFont("Arial", size, bold=True)
        txt = f"-{self.dmg}"
        for ox, oy in [(-2,0),(2,0),(0,-2),(0,2)]:
            s = f.render(txt, True, (120,0,0))
            s.set_alpha(alpha)
            surf.blit(s, (int(self.x)-s.get_width()//2+ox, int(self.y)+oy))
        s = f.render(txt, True, (255, 80, 80))
        s.set_alpha(alpha)
        surf.blit(s, (int(self.x)-s.get_width()//2, int(self.y)))
        if self.life > 35:
            for ang in range(0, 360, 45):
                r = math.radians(ang)
                ex = int(self.x + math.cos(r)*18)
                ey = int(self.y + math.sin(r)*18)
                line_surf = pygame.Surface((40,40), pygame.SRCALPHA)
                pygame.draw.line(line_surf, (255,200,0,alpha),
                                 (20,20), (20+int(math.cos(r)*14), 20+int(math.sin(r)*14)), 2)
                surf.blit(line_surf, (ex-20, ey-20))


# ── Level builder ──────────────────────────────────────────────────────────────
def make_level(space, num):
    """
    Build and return all game objects for a given level number.
    Creates pigs, blocks, and the bird queue for levels 1–5.

    Levels increase in complexity:
      1 - Simple single tower, one pig
      2 - Two towers plus a stone pillar, three pigs
      3 - Two stone towers with roofs, three pigs
      4 - Three stone towers with shelves, five pigs
      5 - Large three-tower fortress with 8 pigs and 7 birds

    Returns (birds_list, pigs_list, blocks_list).
    Inner helper pig() places a pig above the ground by a given pixel offset.
    Inner helper box() places a block measured from the ground upward.
    """
    pigs,blocks=[],[]
    GY=GROUND_Y

    def pig(x, above=0):
        """Place a pig centred at x, with its base `above` pixels above ground."""
        pigs.append(Pig(space, x, GY - Pig.RADIUS - above))

    def box(lx, above, w, h, mat="wood"):
        """Place a block with left edge at lx and bottom `above` pixels above ground."""
        y = GY - above - h
        blocks.append(Block(space, lx, y, w, h, mat))

    if num==1:
        birds=[Bird, Bird, BlueBird]
        box(680,  0, 18,130)
        box(798,  0, 18,130)
        box(680,130,136, 20)
        pig(748,158)

    elif num==2:
        birds=[Bird, YellowBird, Bird, BlueBird]
        for bx in (620,800):
            box(bx,   0, 18,130)
            box(bx+82,0, 18,130)
            box(bx,  130,100, 20)
            pig(bx+50,155)
        box(720,0,18,80,"stone"); pig(729,95)

    elif num==3:
        birds=[BlackBird,YellowBird,BlueBird,Bird,Bird]
        for tx in (620, 790):
            box(tx,    0, 18, 160, "stone")
            box(tx+52, 0, 18, 160, "stone")
            box(tx,  160, 70,  18, "stone")
            pig(tx+35, 178)
        pig(705, 0)

    elif num==4:
        birds=[BlackBird,BlackBird,YellowBird,BlueBird,BlueBird]
        for tx in (570, 730, 890):
            box(tx,    0, 18, 200, "stone")
            box(tx+54, 0, 18, 200, "stone")
            box(tx,  100, 72,  16, "wood")
            box(tx,  200, 72,  18, "stone")
            pig(tx+36, 218)
        pig(650, 0); pig(810, 0)

    else:
        birds=[BlackBird, YellowBird, Bird, BlueBird, BlackBird, YellowBird, Bird]
        # Left tower
        box(520,   0, 18, 180, "stone")
        box(590,   0, 18, 180, "stone")
        box(520, 180, 88,  18, "stone")
        box(520,  90, 88,  18, "wood")
        pig(564, 198); pig(564, 108)
        # Centre tower
        box(660,   0, 18, 260, "stone")
        box(740,   0, 18, 260, "stone")
        box(660, 260, 98,  18, "stone")
        box(660, 130, 98,  18, "stone")
        box(660,  60, 98,  18, "wood")
        pig(709, 278); pig(709, 148); pig(709, 78)
        # Right tower
        box(810,   0, 18, 180, "stone")
        box(880,   0, 18, 180, "stone")
        box(810, 180, 88,  18, "stone")
        box(810,  90, 88,  18, "wood")
        pig(854, 198); pig(854, 108)
        # Ground pigs
        pig(630, 0); pig(790, 0)

    return [b(space,(SLING_X,SLING_REST_Y)) for b in birds], pigs, blocks


# ── Game ───────────────────────────────────────────────────────────────────────
class Game:
    """
    Main game controller. Manages the game loop, state machine, physics space,
    all game objects, input handling, rendering, and level progression.

    States:
      "start"       — title/start screen shown before first level
      "playing"     — active gameplay
      "level_clear" — overlay shown when all pigs are defeated
      "game_over"   — overlay shown when birds run out with pigs remaining
      "win"         — overlay shown after completing all 5 levels
    """

    def __init__(self):
        """
        Initialise pygame, create the window, load fonts and the background
        image, then set up the first level in the "start" state.
        """
        pygame.init()
        self.screen = pygame.display.set_mode((W,H))
        pygame.display.set_caption("Angry Birds – Python")
        self.font   = pygame.font.SysFont("Arial",22,bold=True)
        self.font_l = pygame.font.SysFont("Arial",48,bold=True)
        self.font_s = pygame.font.SysFont("Arial",18)
        self.clock  = pygame.time.Clock()
        self.bg = pygame.transform.scale(
            pygame.image.load(os.path.join(ASSETS,"background.png")).convert(), (W,H))
        self.sling_img = load("slingshot.png", 80, 160)
        self.level_num=1; self.total_score=0; self.state="start"
        self._init_level()

    def _init_level(self):
        """
        Reset the pymunk physics space and rebuild all level objects for the
        current level number. Creates the ground, left/right boundary walls,
        and ceiling segments. Resets all game state including score, bird queue,
        drag state, timers, and particle/hitmark lists.
        """
        self.space=pymunk.Space()
        self.space.gravity=(0,GRAVITY)

        seg=pymunk.Segment(self.space.static_body,(-500,GROUND_Y),(W+500,GROUND_Y),8)
        seg.elasticity=0.15; seg.friction=2.0; seg.collision_type=1
        self.space.add(seg)

        wall=pymunk.Segment(self.space.static_body,(W,0),(W,GROUND_Y),8)
        wall.elasticity=0.4; wall.friction=0.5; wall.collision_type=1
        self.space.add(wall)

        lwall=pymunk.Segment(self.space.static_body,(0,0),(0,GROUND_Y),8)
        lwall.elasticity=0.4; lwall.friction=0.5; lwall.collision_type=1
        self.space.add(lwall)

        ceil=pymunk.Segment(self.space.static_body,(-500,-H),(W+500,-H),8)
        ceil.elasticity=0.4; ceil.friction=0.0; ceil.collision_type=1
        self.space.add(ceil)

        self.birds_queue,self.pigs,self.blocks=make_level(self.space,self.level_num)
        self.active_birds=[]; self.particles=[]; self.hitmarks=[]
        self.score=0; self.dragging=False
        self.drag_pos=(SLING_X,SLING_REST_Y)
        self.settled_timer=0; self.launch_timer=0
        self.sling_bird=self.birds_queue.pop(0) if self.birds_queue else None
        self._hit_this_launch=set()

    def _freeze(self):
        """
        Pin the slingshot bird in place each frame by zeroing all physics state.
        Called before and after the physics step to prevent the bird drifting.
        Uses the current drag position while the player is pulling back,
        otherwise keeps the bird at the slingshot rest position.
        """
        if self.sling_bird:
            p = self.drag_pos if self.dragging else (SLING_X,SLING_REST_Y)
            self.sling_bird.body.position        = p
            self.sling_bird.body.velocity        = (0,0)
            self.sling_bird.body.angular_velocity= 0
            self.sling_bird.body.force           = (0,0)
            self.sling_bird.body.torque          = 0

    def handle_events(self):
        """
        Process all pygame events for the current frame.

        Start screen: clicking the PLAY button or pressing Enter begins the game.
        Playing: left mouse drag on the slingshot bird aims and releases to launch;
                 SPACE activates the current bird's special ability; R restarts level.
        Other states: any key or click advances to the next screen.
        """
        for ev in pygame.event.get():
            if ev.type==pygame.QUIT: pygame.quit(); sys.exit()
            if self.state=="start":
                if ev.type==pygame.MOUSEBUTTONDOWN and ev.button==1:
                    mx,my=ev.pos
                    bx,by,bw,bh=W//2-120,H//2+80,240,60
                    if bx<=mx<=bx+bw and by<=my<=by+bh:
                        self.state="playing"
                if ev.type==pygame.KEYDOWN and ev.key==pygame.K_RETURN:
                    self.state="playing"
            elif self.state=="playing":
                if ev.type==pygame.MOUSEBUTTONDOWN and ev.button==1:
                    if self.sling_bird and not self.dragging:
                        sp=v2(self.sling_bird.body.position)
                        if dist(ev.pos,sp)<48: self.dragging=True
                if ev.type==pygame.MOUSEMOTION and self.dragging:
                    mx,my=ev.pos
                    dx,dy=mx-SLING_X, my-SLING_FORK_Y
                    d=math.hypot(dx,dy)
                    if d>92: dx,dy=dx/d*92,dy/d*92
                    self.drag_pos=(SLING_X+dx, SLING_FORK_Y+dy)
                if ev.type==pygame.MOUSEBUTTONUP and ev.button==1 and self.dragging:
                    self.dragging=False
                    dpx,dpy=self.drag_pos
                    vx=(SLING_X-dpx)*14; vy=(SLING_FORK_Y-dpy)*14
                    self.sling_bird.launch(vx,vy)
                    self.active_birds.append(self.sling_bird)
                    self.sling_bird=None
                    self.drag_pos=(SLING_X,SLING_REST_Y)
                    self.launch_timer=100
                    self.settled_timer=0
                    self._hit_this_launch=set()
                if ev.type==pygame.KEYDOWN:
                    if ev.key==pygame.K_SPACE: self._use_ability()
                    if ev.key==pygame.K_r: self._init_level()
            else:
                if ev.type in(pygame.KEYDOWN,pygame.MOUSEBUTTONDOWN):
                    if self.state=="level_clear": self._next_level()
                    elif self.state=="game_over":
                        self._init_level(); self.state="playing"
                    elif self.state=="win":
                        self.level_num=1; self.total_score=0
                        self._init_level(); self.state="playing"

    def _use_ability(self):
        """
        Find the first active bird that has not yet used its ability and
        trigger it. Handles the three possible return values:
          "EXPLODE" — calls _explode() for the black bird
          list      — extends active_birds with the new split birds (blue bird)
          []        — no action needed (yellow bird modifies itself directly)
        """
        for b in self.active_birds:
            if b.launched and not b.ability_used:
                r=b.use_ability()
                if r=="EXPLODE": self._explode(b)
                elif isinstance(r,list): self.active_birds.extend(r)
                break

    def _explode(self, bird):
        """
        Trigger a circular explosion centred on the given bird. Spawns 45
        orange particles, then for every pig and block within radius R:
          - Calculates a damage fraction based on distance (closer = more damage)
          - Applies directional impulse outward from the blast centre
          - Calls take_damage() with the scaled damage value
          - Spawns a hit marker above any pig caught in the blast
        Finally marks the bird as dead so it is removed next frame.
        """
        px,py=v2(bird.body.position)
        for _ in range(45): self.particles.append(Particle(px,py,(255,130,20)))
        R,F=180,25000
        for obj in self.pigs+self.blocks:
            op=v2(obj.body.position); d=dist((px,py),op)
            if d<R and d>0:
                frac=1-d/R
                dx2=obj.body.position.x-bird.body.position.x
                dy2=obj.body.position.y-bird.body.position.y
                dmg = (220 if isinstance(obj,Pig) else 180)*frac
                if isinstance(obj,Pig):
                    obj.take_damage(dmg, impulse_vel=(dx2*3, dy2*3))
                    self.hitmarks.append(HitMark(op[0], op[1]-obj.RADIUS-5, int(dmg)))
                else:
                    obj.take_damage(dmg)
                nd=math.hypot(dx2,dy2) or 1
                obj.body.apply_impulse_at_world_point(
                    (dx2/nd*F*frac,dy2/nd*F*frac),obj.body.position)
        bird.dead=True

    def _next_level(self):
        """
        Advance to the next level by incrementing level_num and re-initialising
        all game objects. Adds the current level score to the running total.
        Transitions to the "win" state instead if level 5 has been completed.
        """
        self.total_score+=self.score; self.level_num+=1
        if self.level_num>5: self.state="win"
        else: self._init_level(); self.state="playing"

    def update(self):
        """
        Main game logic update called once per frame.

        Steps the pymunk physics simulation three times per frame for stability,
        with _freeze() called before and after to hold the slingshot bird still.

        Processes hits from check_hits(), applying damage and spawning hit markers.
        Resets the per-launch hit set when a bird slows below speed 80 so it
        can register new hits on subsequent contacts.

        Cleans up dead birds, pigs, and blocks, spawning particles on removal
        and adding score for each destroyed object.

        Loads the next queued bird onto the slingshot 5 seconds (300 frames)
        after the previous launch, pushing old birds aside first.

        Checks win/lose conditions: level_clear when all pigs are dead,
        game_over when all birds are used and pigs remain.
        """
        if self.state!="playing": return
        self._freeze()
        dt=1/FPS
        for _ in range(3): self.space.step(dt/3)
        self._freeze()

        hits=check_hits(self.active_birds,self.pigs,self.blocks,bird_vels=True)
        for obj,dmg,bvel in hits:
            key=id(obj)
            if key not in self._hit_this_launch:
                if isinstance(obj, Pig):
                    obj.take_damage(dmg, impulse_vel=bvel)
                else:
                    obj.take_damage(dmg)
                self._hit_this_launch.add(key)
                px2,py2 = v2(obj.body.position)
                rad2 = obj.RADIUS if isinstance(obj,Pig) else min(obj.w,obj.h)//2
                self.hitmarks.append(HitMark(px2, py2-rad2-5, int(dmg)))

        for b in self.active_birds:
            if b.body.velocity.length < 80:
                self._hit_this_launch.discard(id(b))

        if self.launch_timer>0: self.launch_timer-=1
        for b in self.active_birds: b.update()
        for pig in self.pigs: pig.update()

        for b in [b for b in self.active_birds if b.dead]:
            px,py=v2(b.body.position)
            for _ in range(8): self.particles.append(Particle(px,py,b.colour))
            b.remove()
        self.active_birds=[b for b in self.active_birds if not b.dead]

        for pig in [p for p in self.pigs if p.dead]:
            px,py=v2(pig.body.position)
            for _ in range(20): self.particles.append(Particle(px,py,PIG_COL))
            pig.remove(); self.score+=500
        self.pigs=[p for p in self.pigs if not p.dead]

        for blk in [b for b in self.blocks if b.dead]:
            px,py=v2(blk.body.position)
            for _ in range(8): self.particles.append(Particle(px,py,blk.colour))
            blk.remove(); self.score+=100
        self.blocks=[b for b in self.blocks if not b.dead]

        for p in self.particles: p.update()
        self.particles=[p for p in self.particles if p.life>0]
        for hm in self.hitmarks: hm.update()
        self.hitmarks=[hm for hm in self.hitmarks if hm.life>0]

        if self.sling_bird is None and not self.dragging and self.launch_timer==0 and self.birds_queue:
            self.settled_timer += 1
            if self.settled_timer > 300:
                self.settled_timer=0
                for b in self.active_birds:
                    b.body.velocity = (abs(b.body.velocity.x)+50, b.body.velocity.y)
                    b.dead_timer = getattr(b, "dead_timer", 0)
                self.sling_bird=self.birds_queue.pop(0)
                self.sling_bird.body.position=(SLING_X,SLING_REST_Y)
                self.sling_bird.body.velocity=(0,0)

        if len(self.pigs)==0 and self.state=="playing":
            self.score+=(len(self.birds_queue)+(1 if self.sling_bird else 0))*300
            self.state="level_clear"
        elif self.sling_bird is None and not self.birds_queue and not self.active_birds and len(self.pigs)>0:
            self.state="game_over"

    def draw(self):
        """
        Render the complete frame in correct draw order:
        background → ground → slingshot back → trajectory preview →
        blocks → pigs → active birds → slingshot bird → slingshot front →
        rubber bands → particles → hit markers → HUD → overlay screens.
        Calls pygame.display.flip() to present the finished frame.
        """
        self.screen.blit(self.bg,(0,0))
        self._draw_ground()
        self._draw_slingshot_back()
        if self.dragging and self.sling_bird: self._draw_trajectory()
        for blk in self.blocks: blk.draw(self.screen)
        for pig in self.pigs:   pig.draw(self.screen)
        for b in self.active_birds: b.draw(self.screen)
        if self.sling_bird: self.sling_bird.draw(self.screen)
        self._draw_slingshot_front()
        if self.dragging and self.sling_bird:
            bx,by=int(self.drag_pos[0]),int(self.drag_pos[1])
            pygame.draw.line(self.screen,(90,50,10),(SLING_X-17,SLING_FORK_Y),(bx,by),4)
            pygame.draw.line(self.screen,(90,50,10),(SLING_X+17,SLING_FORK_Y),(bx,by),4)
        for p in self.particles: p.draw(self.screen)
        for hm in self.hitmarks: hm.draw(self.screen, self.font)
        self._draw_hud()
        if self.state=="start": self._draw_start_screen()
        elif self.state!="playing": self._draw_overlay()
        pygame.display.flip()

    def _draw_ground(self):
        """
        Draw the grey ground rectangle below GROUND_Y and a darker
        horizontal line along the top edge to separate it from the sky.
        """
        pygame.draw.rect(self.screen,(110,110,110),(0,GROUND_Y,W,H-GROUND_Y))
        pygame.draw.line(self.screen,(80,80,80),(0,GROUND_Y),(W,GROUND_Y),3)

    def _draw_slingshot_back(self):
        """
        Draw the slingshot sprite behind all game objects so the bird
        appears to sit between the two forks of the slingshot.
        """
        img=self.sling_img
        rect=img.get_rect(midbottom=(SLING_X, GROUND_Y+4))
        self.screen.blit(img,rect)

    def _draw_slingshot_front(self):
        """
        Draw the elastic rubber band lines from the slingshot fork tips
        to the bird's resting position when not dragging.
        """
        if not self.dragging and self.sling_bird:
            brx,bry=SLING_X,SLING_REST_Y
            pygame.draw.line(self.screen,(90,50,10),(SLING_X-17,SLING_FORK_Y),(brx,bry),3)
            pygame.draw.line(self.screen,(90,50,10),(SLING_X+17,SLING_FORK_Y),(brx,bry),3)

    def _draw_trajectory(self):
        """
        Draw a dotted preview arc showing where the bird will fly if released
        at the current drag position. Uses the projectile motion formula to
        calculate the predicted path, drawing fading white circles along it.
        """
        dpx,dpy=self.drag_pos
        vx=(SLING_X-dpx)*14; vy=(SLING_FORK_Y-dpy)*14
        for i in range(1,44):
            t=i*0.06
            nx=dpx+vx*t; ny=dpy+vy*t+0.5*GRAVITY*t*t
            sp=(int(nx),int(ny))
            if 0<=sp[0]<=W and 0<=sp[1]<=H:
                r=max(2,5-i//9); a=max(40,210-i*5)
                s=pygame.Surface((r*2,r*2),pygame.SRCALPHA)
                pygame.draw.circle(s,(255,255,255,a),(r,r),r)
                self.screen.blit(s,(sp[0]-r,sp[1]-r))

    def _draw_hud(self):
        """
        Draw the heads-up display: a semi-transparent top bar showing
        the current score, level indicator, and control hints.
        Draws small bird sprite icons at the bottom of the screen
        representing the remaining birds in the queue.
        """
        bar=pygame.Surface((W,44),pygame.SRCALPHA)
        bar.fill((0,0,0,110)); self.screen.blit(bar,(0,0))
        sc=self.font.render(f"Score: {self.score+self.total_score}",True,WHITE)
        lv=self.font.render(f"Level {self.level_num} / 5",True,WHITE)
        self.screen.blit(sc,(12,10))
        self.screen.blit(lv,(W//2-lv.get_width()//2,10))
        hint=self.font_s.render("SPACE=ability   R=restart",True,(200,200,200))
        self.screen.blit(hint,(W-hint.get_width()-10,14))
        cm={Bird:(220,50,50),BlueBird:(70,130,220),YellowBird:(240,200,30),BlackBird:(60,60,60)}
        types=([type(self.sling_bird)] if self.sling_bird else [])+[type(b) for b in self.birds_queue]
        bqy=H-38
        for i,bt in enumerate(types):
            d=30
            try:
                cls_map={Bird:"bird_red.png",BlueBird:"bird_blue.png",
                         YellowBird:"bird_yellow.png",BlackBird:"bird_black.png"}
                img=load(cls_map[bt],d,d)
                self.screen.blit(img,(10+i*36, bqy-d//2))
            except:
                pygame.draw.circle(self.screen,cm.get(bt,(200,200,200)),(25+i*36,bqy),14)

    def _draw_overlay(self):
        """
        Draw a semi-transparent dark overlay with a title, score summary,
        and instruction prompt for the level_clear, game_over, and win states.
        Each state uses a different colour and message.
        """
        ov=pygame.Surface((W,H),pygame.SRCALPHA); ov.fill((0,0,0,175))
        self.screen.blit(ov,(0,0))
        if self.state=="level_clear":
            msg,col=f"Level {self.level_num} Clear!",(255,220,30)
            sub=f"Score: {self.score}     Total: {self.total_score+self.score}"
            sub2="Click or press any key for next level..."
        elif self.state=="game_over":
            msg,col="Game Over!",(220,60,60)
            sub=f"Score: {self.score}"; sub2="Click or press any key to retry..."
        else:
            msg,col="You Win! Congratulations!",(80,220,80)
            sub=f"Final Score: {self.total_score+self.score}"
            sub2="Click or press any key to play again..."
        for surf,y in [
            (self.font_l.render(msg,True,col),  H//2-80),
            (self.font.render(sub,True,WHITE),   H//2),
            (self.font_s.render(sub2,True,GREY), H//2+60),
        ]:
            self.screen.blit(surf,(W//2-surf.get_width()//2,y))

    def _draw_start_screen(self):
        """
        Draw the animated title/start screen over the background.
        Shows the game title in royal blue, the project credit subtitle,
        the team members' names, a hover-responsive PLAY button,
        an Enter key hint, and decorative bird sprites along the bottom.
        """
        self.screen.blit(self.bg,(0,0))
        self._draw_ground()
        ov=pygame.Surface((W,H),pygame.SRCALPHA)
        ov.fill((0,0,0,150))
        self.screen.blit(ov,(0,0))

        font_title = pygame.font.SysFont("Arial",78,bold=True)
        font_sub   = pygame.font.SysFont("Arial",28,bold=True)
        font_names = pygame.font.SysFont("Arial",22)
        font_hint  = pygame.font.SysFont("Arial",18)

        shadow = font_title.render("Angry Birds", True, (10,20,80))
        self.screen.blit(shadow,(W//2-shadow.get_width()//2+4,H//2-194))
        title = font_title.render("Angry Birds", True, (30,80,220))
        self.screen.blit(title,(W//2-title.get_width()//2,H//2-198))

        sub = font_sub.render("A Project by", True, (255,220,100))
        self.screen.blit(sub,(W//2-sub.get_width()//2,H//2-100))

        names = font_names.render("Shaun, Paulina, Sebastian & Johannes", True, WHITE)
        self.screen.blit(names,(W//2-names.get_width()//2,H//2-62))

        bx,by,bw,bh = W//2-120,H//2+60,240,62
        mx,my = pygame.mouse.get_pos()
        hovered = bx<=mx<=bx+bw and by<=my<=by+bh
        btn_col  = (60,120,255) if hovered else (30,80,220)
        btn_col2 = (120,180,255) if hovered else (80,140,255)
        pygame.draw.rect(self.screen, btn_col,  (bx,by,bw,bh),   border_radius=14)
        pygame.draw.rect(self.screen, btn_col2, (bx,by,bw,bh),   border_radius=14, width=3)
        btn_txt = pygame.font.SysFont("Arial",30,bold=True).render("PLAY!", True, WHITE)
        self.screen.blit(btn_txt,(bx+bw//2-btn_txt.get_width()//2, by+bh//2-btn_txt.get_height()//2))

        hint = font_hint.render("or press Enter", True, (180,180,180))
        self.screen.blit(hint,(W//2-hint.get_width()//2, by+bh+14))

        for i,(btype,_) in enumerate([("bird_red.png",""),("bird_yellow.png",""),
                                       ("bird_blue.png",""),("bird_black.png","")]):
            img = load(btype,55,55)
            self.screen.blit(img,(W//2 - 110 + i*72, H//2 + 168))

    def run(self):
        """
        The main game loop. Runs at FPS frames per second indefinitely.
        Each iteration: processes input events, updates game logic,
        renders the frame, then sleeps until the next tick.
        """
        while True:
            self.handle_events()
            self.update()
            self.draw()
            self.clock.tick(FPS)


import asyncio

async def main():
    """
    Async entry point required by pygbag to run the game in the browser.
    Replaces the standard synchronous game loop with an async version that
    yields control back to the browser each frame via asyncio.sleep(0).
    """
    game = Game()
    while True:
        game.handle_events()
        game.update()
        game.draw()
        await asyncio.sleep(0)

asyncio.run(main())