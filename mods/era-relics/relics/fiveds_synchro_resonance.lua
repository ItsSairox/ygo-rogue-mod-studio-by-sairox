do local used=-1
local given={} local function give() for c in Duel.GetMatchingGroup(Card.IsMonster,0,LOCATION_HAND|LOCATION_DECK|LOCATION_EXTRA|LOCATION_GRAVE|LOCATION_REMOVED|LOCATION_MZONE,0,nil):Iter() do if not given[c] then given[c]=true
 local s=Effect.CreateEffect(c) s:SetDescription(1111) s:SetCategory(CATEGORY_LVCHANGE) s:SetType(EFFECT_TYPE_IGNITION) s:SetProperty(EFFECT_FLAG_UNCOPYABLE) s:SetRange(LOCATION_MZONE)
 s:SetCondition(function(e,tp) local h=e:GetHandler() return h:GetOwner()==tp and used~=Duel.GetTurnCount() end)
 s:SetTarget(function(e,tp,eg,ep,ev,re,r,rp,chk) local h=e:GetHandler() if chk==0 then return h:IsFaceup() and h:HasLevel() end used=Duel.GetTurnCount() end)
 s:SetOperation(function(e,tp) local h=e:GetHandler() Relic.Flash() if not (h:IsRelateToEffect(e) and h:IsFaceup() and h:HasLevel()) then return end local lv=h:GetLevel() local t={} for i=math.max(1,lv-2),math.min(12,lv+2) do if i~=lv then t[#t+1]=i end end if #t==0 then return end Duel.Hint(HINT_SELECTMSG,tp,HINTMSG_LVRANK) local v=Duel.AnnounceNumber(tp,table.unpack(t)) local x=Effect.CreateEffect(h) x:SetType(EFFECT_TYPE_SINGLE) x:SetProperty(EFFECT_FLAG_CANNOT_DISABLE) x:SetCode(EFFECT_CHANGE_LEVEL) x:SetValue(v) x:SetReset(RESET_EVENT|RESETS_STANDARD|RESET_PHASE|PHASE_END) h:RegisterEffect(x) end)
 c:RegisterEffect(s)
end end end give()
local d=Effect.GlobalEffect() d:SetType(EFFECT_TYPE_FIELD|EFFECT_TYPE_CONTINUOUS) d:SetCode(EVENT_PHASE_START|PHASE_DRAW) d:SetOperation(function() give() end) Duel.RegisterEffect(d,0) end
do local used=-1
local given={} local function give() for c in Duel.GetMatchingGroup(Card.IsMonster,0,LOCATION_HAND|LOCATION_DECK|LOCATION_EXTRA|LOCATION_GRAVE|LOCATION_REMOVED|LOCATION_MZONE,0,nil):Iter() do if not given[c] then given[c]=true
 local s=Effect.CreateEffect(c) s:SetDescription(1125) s:SetCategory(0) s:SetType(EFFECT_TYPE_IGNITION) s:SetProperty(EFFECT_FLAG_UNCOPYABLE) s:SetRange(LOCATION_MZONE)
 s:SetCondition(function(e,tp) local h=e:GetHandler() return h:GetOwner()==tp and used~=Duel.GetTurnCount() end)
 s:SetTarget(function(e,tp,eg,ep,ev,re,r,rp,chk) local h=e:GetHandler() if chk==0 then return h:IsFaceup() and h:HasLevel() and not h:IsType(TYPE_TUNER) end used=Duel.GetTurnCount() end)
 s:SetOperation(function(e,tp) local h=e:GetHandler() Relic.Flash() if not (h:IsRelateToEffect(e) and h:IsFaceup()) then return end local x=Effect.CreateEffect(h) x:SetType(EFFECT_TYPE_SINGLE) x:SetProperty(EFFECT_FLAG_CANNOT_DISABLE) x:SetCode(EFFECT_ADD_TYPE) x:SetValue(TYPE_TUNER) x:SetReset(RESET_EVENT|RESETS_STANDARD|RESET_PHASE|PHASE_END) h:RegisterEffect(x) end)
 c:RegisterEffect(s)
end end end give()
local d=Effect.GlobalEffect() d:SetType(EFFECT_TYPE_FIELD|EFFECT_TYPE_CONTINUOUS) d:SetCode(EVENT_PHASE_START|PHASE_DRAW) d:SetOperation(function() give() end) Duel.RegisterEffect(d,0) end
do local function mats(tp) return Duel.GetMatchingGroup(function(m) return m:IsMonster() and (m:IsLocation(LOCATION_GRAVE) or m:IsFaceup()) and m:IsAbleToRemove() end,tp,LOCATION_MZONE|LOCATION_GRAVE,0,nil) end
local given={} local function give() for c in Duel.GetMatchingGroup(Card.IsType,0,LOCATION_EXTRA,0,nil,TYPE_SYNCHRO):Iter() do if not given[c] then given[c]=true
 local mt=c:GetMetatable() local p=mt and mt.synchro_type==1 and mt.synchro_parameters
 if p then local e=Effect.CreateEffect(c) e:SetDescription(1172) e:SetType(EFFECT_TYPE_FIELD) e:SetCode(EFFECT_SPSUMMON_PROC) e:SetProperty(EFFECT_FLAG_UNCOPYABLE|EFFECT_FLAG_IGNORE_IMMUNE) e:SetRange(LOCATION_EXTRA) e:SetValue(SUMMON_TYPE_SYNCHRO)
  e:SetCondition(function(e,c,smat,mg) if c==nil then return true end local tp=c:GetControler() if c:GetOwner()~=tp then return false end
   local g=mats(tp) if not g:IsExists(Card.IsLocation,1,nil,LOCATION_GRAVE) then return false end return Synchro.Condition(table.unpack(p,1,11))(e,c,smat,g) end)
  e:SetTarget(function(e,tp,eg,ep,ev,re,r,rp,chk,c,smat,mg) return Synchro.Target(table.unpack(p,1,11))(e,tp,eg,ep,ev,re,r,rp,chk,c,smat,mats(tp)) end)
  e:SetOperation(function(e,tp,eg,ep,ev,re,r,rp,c,smat,mg) Relic.Flash() Synchro.Send=2 Synchro.Operation(e,tp,eg,ep,ev,re,r,rp,c,smat,mg) end)
  c:RegisterEffect(e) end
end end end give()
local d=Effect.GlobalEffect() d:SetType(EFFECT_TYPE_FIELD|EFFECT_TYPE_CONTINUOUS) d:SetCode(EVENT_PHASE_START|PHASE_DRAW) d:SetOperation(function() give() end) Duel.RegisterEffect(d,0) end
