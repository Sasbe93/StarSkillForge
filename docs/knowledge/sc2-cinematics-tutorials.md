# SC2 cinematic tutorials (web research)

Sources found by web search (2027-01-01):

- StarCraft II Editor Tutorials, Trigger Module Part 4 (victory cinematic,
  placed cameras, cinematic mode, fades):
  https://s2editor-guides.readthedocs.io/Classic_Tutorials/02_Trigger_Module/4/
- Camera Actions guide (Apply Camera Object/Property, Pan Camera, Make Camera
  Look At, Follow Unit Group, Lock Camera Input, transitions with initial
  velocity and deceleration):
  https://s2editor-guides.readthedocs.io/New_Tutorials/03_Trigger_Editor/046_Camera_Actions/
- Trigger Module Part 3 (points, camera pan at map init, fade in):
  https://s2editor-guides.readthedocs.io/Classic_Tutorials/02_Trigger_Module/3/

Techniques applied: dynamic camera movement between shots (changing target,
distance, pitch and yaw with blend time instead of static talking shots),
unit movement and attacks on screen while lines play, visible effects
(projectile launch/flight/impact, warp-ins, weapons) as show-don't-tell,
cinematic mode letterbox with skippable trigger and fade in/out. A cinematic
needs a minimum of moving shots and scripted actions (story_delivery check),
never a static talking shot sequence.
