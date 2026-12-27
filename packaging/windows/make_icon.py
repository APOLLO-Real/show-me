import sys; from PIL import Image, ImageDraw
z=1024; m=Image.new('RGBA',(z,z)); d=ImageDraw.Draw(m); d.rounded_rectangle((32,32,z-32,z-32),200,(17,20,27,255)); d.rounded_rectangle((180,200,700,560),70,outline=(204,255,51,255),width=44)
q=[(560+x*24,430+y*24) for x,y in ((0,0),(0,19),(4.6,14.9),(7.7,21.6),(10.9,20.1),(7.9,13.6),(13.8,13.2))]; d.line([*q,q[0],q[1]],(17,20,27,255),90,'curve'); d.polygon(q,(245,245,240,255))
m.resize((256,256),1).save(sys.argv[1]+'.png'); m.resize((256,256),1).save(sys.argv[1]+'.ico',sizes=[(s,s) for s in (16,24,32,48,64,256)])
