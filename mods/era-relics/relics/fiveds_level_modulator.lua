do local used=-1
local given={} local function give() for c in Duel.GetMatchingGroup(Card.IsMonster,0,LOCATION_HAND|LOCATION_DECK|LOCATION_EXTRA|LOCATION_GRAVE|LOCATION_REMOVED|LOCATION_MZONE,0,nil):Iter() do if not given[c] then given[c]=true
 local s=Effect.CreateEffect(c) s:SetDescription(1111) s:SetCategory(CATEGORY_LVCHANGE) s:SetType(EFFECT_TYPE_IGNITION) s:SetProperty(EFFECT_FLAG_UNCOPYABLE) s:SetRange(LOCATION_MZONE)
 s:SetCondition(function(e,tp) local h=e:GetHandler() return h:GetOwner()==tp and used~=Duel.GetTurnCount() end)
 s:SetTarget(function(e,tp,eg,ep,ev,re,r,rp,chk) local h=e:GetHandler() if chk==0 then return h:IsFaceup() and h:HasLevel() end used=Duel.GetTurnCount() end)
 s:SetOperation(function(e,tp) local h=e:GetHandler() Relic.Flash() if not (h:IsRelateToEffect(e) and h:IsFaceup() and h:HasLevel()) then return end local lv=h:GetLevel() local t={} for i=math.max(1,lv-2),math.min(12,lv+2) do if i~=lv then t[#t+1]=i end end if #t==0 then return end Duel.Hint(HINT_SELECTMSG,tp,HINTMSG_LVRANK) local v=Duel.AnnounceNumber(tp,table.unpack(t)) local x=Effect.CreateEffect(h) x:SetType(EFFECT_TYPE_SINGLE) x:SetProperty(EFFECT_FLAG_CANNOT_DISABLE) x:SetCode(EFFECT_CHANGE_LEVEL) x:SetValue(v) x:SetReset(RESET_EVENT|RESETS_STANDARD|RESET_PHASE|PHASE_END) h:RegisterEffect(x) end)
 c:RegisterEffect(s)
end end end give()
local d=Effect.GlobalEffect() d:SetType(EFFECT_TYPE_FIELD|EFFECT_TYPE_CONTINUOUS) d:SetCode(EVENT_PHASE_START|PHASE_DRAW) d:SetOperation(function() give() end) Duel.RegisterEffect(d,0) end
