"""Exercise the built UI in Chromium with isolated synthetic API contract fixtures.
No access to real pets, recordings, passwords, providers, or payments.
"""
import io
import json
import os
import shutil
import struct
import wave
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

URL=os.getenv('ZOOLINGO_TEST_URL','http://127.0.0.1:4175')
SCREENSHOTS=os.getenv('ZOOLINGO_SCREENSHOTS')
PET={'id':1,'name':'Fixture Pet','species':'dog','breed':'Mixed','age_years':2,'avatar_emoji':'🐾'}
DASH={'total_pets':1,'pets':[PET],'due_vaccinations':[],'due_care_tasks':[{'task':'Synthetic care task','pet':'Fixture Pet','status':'due'}],'emergency_vets':[]}
SAMPLE={'status':'success','data':{'animal':'Dog','emotion':'Happy','translation':'Scripted example text, not a measured classification.','demo_mode':True,'classifier':'scripted_demo','confidence':None,'score_type':'not_measured','interpretation_notice':'Scripted example, not a validated translation.','language':'en-IN'}}
MEM=io.BytesIO()
with wave.open(MEM,'wb') as out: out.setnchannels(1);out.setsampwidth(2);out.setframerate(8000);out.writeframes(struct.pack('<800h',*([100]*800)))
WAV=MEM.getvalue()

def save(page,name):
    if SCREENSHOTS:
        target=Path(SCREENSHOTS);target.mkdir(parents=True,exist_ok=True);page.screenshot(path=str(target/name),full_page=True,animations='disabled')

def setup(context, mode):
    def handle(route):
        url=route.request.url
        if url.startswith(URL+'/api/petcare/dashboard'):
            route.fulfill(status=401 if mode.get('dashboard_error') else 200,json={'detail':'Authorization required'} if mode.get('dashboard_error') else DASH)
        elif url.startswith(URL+'/api/petcare/pets'):
            route.fulfill(json=[PET])
        elif url.startswith(URL+'/api/languages'):
            route.fulfill(json={'languages':[{'code':'hi-IN','voices':['shubh']},{'code':'en-IN','voices':['neha']}]})
        elif url.startswith(URL+'/api/demo/sounds'):
            route.fulfill(json={'sounds':[]})
        elif url.startswith(URL+'/api/demo/'):
            route.fulfill(json=SAMPLE)
        elif url.startswith(URL+'/api/process-audio'):
            if mode.get('legacy'):
                route.fulfill(json={'status':'success','data':{'animal':'Dog','emotion':'Happy','translation':'DO NOT SHOW HEURISTIC','classifier':'legacy','confidence':.94}})
            else:
                route.fulfill(status=422,json={'detail':'Unknown or uncertain audio event, or classifier unavailable. No translation or conversion used.'})
        elif url.startswith(URL+'/demo-audio/'):
            route.fulfill(content_type='audio/wav',body=WAV)
        elif url.startswith(URL+'/'):
            route.continue_()
        else:
            mode.setdefault('external',[]).append(url);route.abort()
    context.route('**/*',handle)
    page=context.new_page(); page.on('pageerror',lambda e:mode.setdefault('errors',[]).append(str(e)))
    return page

with sync_playwright() as p:
    binary=os.getenv('CHROMIUM_EXECUTABLE')
    browser=p.chromium.launch(headless=True,**({'executable_path':binary} if binary else {}),args=['--no-sandbox'])
    state={}; ctx=browser.new_context(viewport={'width':1440,'height':1000}); page=setup(ctx,state)
    page.goto(URL);expect(page.get_by_role('heading',name='Listen closer. Care better.')).to_be_visible();expect(page.get_by_text('Fixture Pet')).to_have_count(2)
    assert page.locator('body').evaluate('(e)=>e.scrollWidth<=window.innerWidth')
    assert page.locator('link[rel="icon"]').get_attribute('href')=='/zoolingo-mark.svg'
    save(page,'zoolingo-desktop.png')
    page.keyboard.press('Tab');expect(page.get_by_text('Skip to content')).to_be_focused();page.keyboard.press('Enter')
    page.get_by_role('link',name='Open sound lab').click();expect(page.get_by_role('heading',name='Sound lab.')).to_be_visible()
    page.get_by_role('button',name='English').click();expect(page.get_by_role('button',name='neha')).to_be_visible()
    save(page,'zoolingo-lab.png')
    page.get_by_role('button',name='Try a demo').click();page.get_by_role('textbox',name='Search scripted examples').fill('Happy Dog');page.get_by_role('button',name='Happy Dog Joyful barking').click();expect(page.get_by_text('No measured score · scripted example')).to_be_visible();expect(page.get_by_text('Scripted example text, not a measured classification.')).to_be_visible()
    page.get_by_role('button',name='Session history').click();expect(page.get_by_role('dialog',name='Session history')).to_be_visible();page.get_by_role('button',name='Clear All').click();expect(page.get_by_text('No interpretations in this session')).to_be_visible();page.get_by_role('button',name='Close session history').click()
    page.get_by_role('button',name='Record / upload').click();page.locator('input[type=file]').set_input_files({'name':'synthetic.wav','mimeType':'audio/wav','buffer':WAV});expect(page.get_by_text('Unknown or uncertain audio event, or classifier unavailable. No translation or conversion used.')).to_be_visible();expect(page.get_by_role('heading',name='No result')).to_be_visible()
    state['legacy']=True;page.locator('input[type=file]').set_input_files({'name':'synthetic.wav','mimeType':'audio/wav','buffer':WAV});expect(page.get_by_text('The response lacks the required evidence labels. No result is displayed.')).to_be_visible();assert page.get_by_text('DO NOT SHOW HEURISTIC').count()==0
    state['dashboard_error']=True;page.goto(URL);expect(page.get_by_text('Care overview is unavailable')).to_be_visible();assert page.get_by_text('Fixture Pet').count()==0
    assert not state.get('errors'),state; assert not state.get('external'),state
    ctx.close()
    for width,reduced_motion in [(390,'reduce'),(1440,'reduce'),(390,'no-preference')]:
        state={};ctx=browser.new_context(viewport={'width':width,'height':844},reduced_motion=reduced_motion);page=setup(ctx,state);page.goto(URL);expect(page.get_by_text('Fixture Pet')).to_have_count(2)
        assert page.locator('body').evaluate('(e)=>e.scrollWidth<=window.innerWidth')
        if width==390:
            expect(page.get_by_role('button',name='Open navigation')).to_be_visible();page.get_by_role('button',name='Open navigation').click();expect(page.get_by_role('navigation',name='Main navigation')).to_be_visible();page.get_by_role('link',name='Sound lab',exact=True).click();expect(page.get_by_role('heading',name='Sound lab.')).to_be_visible();expect(page.get_by_role('button',name='Open navigation')).to_be_visible();assert page.locator('body').evaluate('(e)=>e.scrollWidth<=window.innerWidth')
            if reduced_motion=='reduce':save(page,'zoolingo-mobile-lab.png');page.goto(URL);expect(page.get_by_text('Fixture Pet')).to_have_count(2);save(page,'zoolingo-mobile.png')
        if reduced_motion=='reduce':assert page.locator('.field-signal').first.evaluate("e=>parseFloat(getComputedStyle(e).animationDuration)<0.1")
        assert not state.get('errors'),state;assert not state.get('external'),state;ctx.close()
    browser.close()
    print('PASS desktop/mobile/reduced-motion, keyboard, navigation, dashboard success & auth error, demo history, upload abstention, legacy denial, no external requests')
