"""Deterministic pointer gestures; taps wait briefly to disambiguate double taps."""
import math
class Gestures:
    def __init__(self):self.down=None;self.pending=None;self.distance=0;self.last=None
    def feed(self,kind,pos,now):
        out=[]
        if kind=='down':self.down=(pos,now);self.last=pos;self.distance=0
        elif kind=='move' and self.down:
            self.distance+=math.dist(pos,self.last);self.last=pos
        elif kind=='up' and self.down:
            start,t=self.down;self.distance+=math.dist(pos,self.last);self.down=None
            if self.distance>=35:out=[('pet',pos)]
            elif now-t>=.65:out=[('longpress',pos)]
            elif self.pending and now-self.pending[1]<=.32 and math.dist(pos,self.pending[0])<30:
                self.pending=None;out=[('doubletap',pos)]
            else:self.pending=(pos,now)
        if out:self.pending=None
        return out
    def tick(self,now):
        if self.pending and now-self.pending[1]>.32:
            p=self.pending[0];self.pending=None;return [('tap',p)]
        return []
    def clear(self):self.down=None;self.pending=None
