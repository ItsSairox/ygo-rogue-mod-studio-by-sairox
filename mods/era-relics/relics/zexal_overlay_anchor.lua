do local used=-1
local e=Effect.GlobalEffect() e:SetType(EFFECT_TYPE_FIELD|EFFECT_TYPE_CONTINUOUS) e:SetCode(EVENT_PHASE_START|PHASE_STANDBY)
e:SetCondition(function() return Duel.GetTurnPlayer()==0 and used~=Duel.GetTurnCount() and Duel.IsExistingMatchingCard(function(m) return m:IsFaceup() and m:IsType(TYPE_XYZ) end,0,LOCATION_MZONE,0,1,nil) and Duel.IsExistingMatchingCard(function(m) return m:IsMonster() and not m:IsType(TYPE_TOKEN) end,0,LOCATION_GRAVE,0,1,nil) end)
e:SetOperation(function() used=Duel.GetTurnCount() Relic.Show() if not Duel.SelectYesNo(0,1126) then return end
 Duel.Hint(HINT_SELECTMSG,0,HINTMSG_XMATERIAL) local m=Duel.SelectMatchingCard(0,function(m) return m:IsMonster() and not m:IsType(TYPE_TOKEN) end,0,LOCATION_GRAVE,0,1,1,nil):GetFirst()
 Duel.Hint(HINT_SELECTMSG,0,HINTMSG_FACEUP) local x=Duel.SelectMatchingCard(0,function(m) return m:IsFaceup() and m:IsType(TYPE_XYZ) end,0,LOCATION_MZONE,0,1,1,nil):GetFirst()
 if m and x then Relic.Flash() Duel.Overlay(x,m) end end)
Duel.RegisterEffect(e,0) end
