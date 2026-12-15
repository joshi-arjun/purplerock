from manim import *

class TestScene(Scene):
    def construct(self):
        title = Text("Purplerock Online", color=BLUE).to_edge(UP)
        eq = MathTex(r"\int u\,dv = uv - \int v\,du", font_size=60)
        self.play(Write(title))
        self.play(Write(eq))
        self.wait(1)