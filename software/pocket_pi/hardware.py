"""REV E hardware adapters. Importing this module never claims hardware.

Pi5 uses lgpio via gpiozero; actual RP1 chip selection follows gpiozero detection.
No RPi.GPIO, pigpio, remote GPIO, motor or robot interfaces are used.
"""
import math
import struct
import time
from .render import rgb565

PINS={'ptt':5,'back':6,'menu':16,'amp':22,'backlight':23,'reset':24,'dc':25,'touch_irq':17}

def validate_calibration(c):
    if c is None:return None
    if not isinstance(c,dict):raise ValueError('touch_calibration must be an object or null')
    if set(c)-{'x_min','x_max','y_min','y_max','swap_xy','invert_x','invert_y'}:raise ValueError('Unknown calibration key')
    for axis in ('x','y'):
        lo,hi=c.get(axis+'_min'),c.get(axis+'_max')
        if type(lo) is not int or type(hi) is not int or not 0<=lo<hi<=4095:raise ValueError('Calibration limits must be increasing integers in0..4095')
    for k in ('swap_xy','invert_x','invert_y'):
        if k in c and type(c[k]) is not bool:raise ValueError('Calibration flags must be boolean')
    return c

class ILI9341:
    def __init__(self, spi, dc, reset, backlight, sleep=time.sleep):
        self.spi,self.dc,self.reset,self.backlight=spi,dc,reset,backlight
        self.backlight.off(); reset.off(); sleep(.02); reset.on(); sleep(.12)
        self.command(0x01); sleep(.15)
        self.command(0x28)
        self.command(0x3A,[0x55]) #16bit RGB565
        self.command(0x36,[0x28]) #MV+BGR, landscape; rotation configurable in future calibration
        self.command(0x11); sleep(.12)
        self.command(0x29); sleep(.02);self.backlight.on()
    def command(self,cmd,data=()):
        self.dc.off();self.spi.writebytes2(bytes([cmd]))
        if data:self.dc.on();self.spi.writebytes2(bytes(data))
    def show(self,image):
        if image.size!=(320,240):raise ValueError('Display requires320x240')
        self.command(0x2A,[0,0,1,63]);self.command(0x2B,[0,0,0,239]);self.command(0x2C)
        self.dc.on();self.spi.writebytes2(rgb565(image))
    def close(self):
        self.backlight.off()
        self.command(0x28)

class PiHardware:
    """Explicit opt-in only; resources close on partial construction and exit."""
    def __init__(self, config):
        self.resources=[];self.display=None;self.amp=None;self.last_sensor=0;self.last_touch=0;self.prev={};self.touch_down=False;self.touch_position=(0,0)
        try:
            from gpiozero import Button, DigitalOutputDevice, PWMOutputDevice
            from gpiozero.pins.lgpio import LGPIOFactory
            import spidev
            from smbus2 import SMBus
            factory=LGPIOFactory();self.resources.append(factory)
            def output(pin):
                r=DigitalOutputDevice(pin,initial_value=False,pin_factory=factory);self.resources.append(r);return r
            self.amp=output(PINS['amp'])
            self.buttons={}
            for name in ('ptt','back','menu'):
                b=Button(PINS[name],pull_up=True,bounce_time=.04,pin_factory=factory);self.resources.append(b);self.buttons[name]=b
            irq=Button(PINS['touch_irq'],pull_up=True,pin_factory=factory);self.resources.append(irq);self.irq=irq
            dc,reset=(output(PINS[k]) for k in ('dc','reset'))
            bl=PWMOutputDevice(PINS['backlight'],initial_value=0,frequency=200,pin_factory=factory);self.resources.append(bl);self.bl=bl
            self.calibration=validate_calibration(config.get('touch_calibration'))
            spi=spidev.SpiDev();self.resources.append(spi);spi.open(0,0);spi.max_speed_hz=int(config.get('spi_hz',16000000));spi.mode=0
            self.display=ILI9341(spi,dc,reset,bl)
            touch=spidev.SpiDev();self.resources.append(touch);touch.open(0,1);touch.max_speed_hz=1000000;touch.mode=0;self.touch=touch
            bus=SMBus(1);self.resources.append(bus);self.bus=bus
            self.accel=int(config.get('accel_address',0x53));self.light=int(config.get('light_address',0x23))
            if bus.read_byte_data(self.accel,0x00)!=0xE5:raise RuntimeError('ADXL345 identity mismatch')
            bus.write_byte_data(self.accel,0x31,0x08);bus.write_byte_data(self.accel,0x2D,0x08)
            bus.write_byte(self.light,0x10) #continuous high resolution;first reading after180ms
            self.sensor_ready=time.monotonic()+.18
        except BaseException:
            self.close();raise
    def poll(self,now):
        events=[]
        for k,b in self.buttons.items():
            val=b.is_pressed
            if val and not self.prev.get(k,False):events.append(({'ptt':'listen','back':'cancel','menu':'menu'}[k],None))
            self.prev[k]=val
        pressed=self.irq.is_pressed
        if not pressed and self.touch_down:
            events.append(('pointer_up',self.touch_position));self.touch_down=False
        if pressed and now-self.last_touch>.04:
            #Touch coordinates are diagnostic only until panel calibration is measured.
            y=self.touch.xfer2([0x90,0,0]);x=self.touch.xfer2([0xD0,0,0])
            self.touch.xfer2([0x00,0,0])
            rawx=((x[1]<<8)|x[2])>>3;rawy=((y[1]<<8)|y[2])>>3
            if 0<rawx<4095 and 0<rawy<4095:
                if self.calibration:
                    c=self.calibration;xx=(rawx-c['x_min'])/(c['x_max']-c['x_min']);yy=(rawy-c['y_min'])/(c['y_max']-c['y_min'])
                    if c.get('swap_xy'):xx,yy=yy,xx
                    if c.get('invert_x'):xx=1-xx
                    if c.get('invert_y'):yy=1-yy
                    self.touch_position=(max(0,min(319,int(xx*320))),max(0,min(239,int(yy*240))))
                    events.append(('pointer_move' if self.touch_down else 'pointer_down',self.touch_position));self.touch_down=True
                else: events.append(('touch','Touch: calibrate for menu coordinates'))
            self.last_touch=now
        if now>=self.sensor_ready and now-self.last_sensor>.25:
            data=bytes(self.bus.read_i2c_block_data(self.accel,0x32,6));x,y,z=struct.unpack('<hhh',data)
            tilt=math.degrees(math.atan2(x,math.sqrt(y*y+z*z)))
            #BH1750 is raw two-byte I2C read, not an SMBus register read.
            from smbus2 import i2c_msg
            m=i2c_msg.read(self.light,2);self.bus.i2c_rdwr(m);a=list(m)
            events.extend([('light',((a[0]<<8)|a[1])/1.2),('tilt',tilt)])
            self.last_sensor=now
        return events
    def show(self,im):self.display.show(im)
    def brightness(self,value):
        self.bl.value=max(0,min(100,value))/100
    def speaker(self,on):
        if self.amp:(self.amp.on if on else self.amp.off)()
    def close(self):
        if self.amp:
            try:self.amp.off()
            except Exception:pass
        if self.display:
            try:self.display.close()
            except Exception:pass
        for r in reversed(self.resources):
            try:r.close()
            except Exception:pass
        self.resources=[]
