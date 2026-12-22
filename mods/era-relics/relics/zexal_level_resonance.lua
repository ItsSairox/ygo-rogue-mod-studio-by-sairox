do local used=-1
local given={} local function give() for c in Duel.GetMatchingGroup(Card.IsMonster,0,LOCATION_HAND|LOCATION_DECK|LOCATION_EXTRA|LOCATION_GRAVE|LOCATION_REMOVED|LOCATION_MZONE,0,nil):Iter() do if not given[c] then given[c]=true
 local s=Effect.CreateEffect(c) s:SetDescription(1111) s:SetCategory(CATEGORY_LVCHANGE) s:SetType(EFFECT_TYPE_IGNITION) s:SetProperty(EFFECT_FLAG_UNCOPYABLE) s:SetRange(LOCATION_MZONE)
 s:SetCondition(function(e,tp) local h=e:GetHandler() return h:GetOwner()==tp and used~=Duel.GetTurnCount() end)
 s:SetTarget(function(e,tp,eg,ep,ev,re,r,rp,chk) local h=e:GetHandler() if chk==0 then return Duel.GetMatchingGroupCount(function(m) return m:IsFaceup() and m:HasLevel() end,tp,LOCATION_MZONE,0,nil)>=2 end used=Duel.GetTurnCount() end)
 s:SetOperation(function(e,tp) local h=e:GetHandler() Relic.Flash() local g=Duel.GetMatchingGroup(function(m) return m:IsFaceup() and m:HasLevel() end,tp,LOCATION_MZONE,0,nil) if #g<2 then return end Duel.Hint(HINT_SELECTMSG,tp,HINTMSG_FACEUP) local ref=g:Select(tp,1,1,nil):GetFirst() local lv=ref:GetLevel() for m in g:Iter() do if m~=ref then local x=Effect.CreateEffect(m) x:SetType(EFFECT_TYPE_SINGLE) x:SetProperty(EFFECT_FLAG_CANNOT_DISABLE) x:SetCode(EFFECT_CHANGE_LEVEL) x:SetValue(lv) x:SetReset(RESET_EVENT|RESETS_STANDARD|RESET_PHASE|PHASE_END) m:RegisterEffect(x) end end end)
 c:RegisterEffect(s)
end end end give()
local d=Effect.GlobalEffect() d:SetType(EFFECT_TYPE_FIELD|EFFECT_TYPE_CONTINUOUS) d:SetCode(EVENT_PHASE_START|PHASE_DRAW) d:SetOperation(function() give() end) Duel.RegisterEffect(d,0) end
